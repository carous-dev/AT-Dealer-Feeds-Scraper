from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _looks_like_inventory_entry(entry: Dict[str, Any]) -> bool:
    """Return True when the item already appears to be a mapped inventory row."""
    if not isinstance(entry, dict):
        return False
    if "payload" in entry or "advertTrackingData" in entry:
        return False
    has_identity = entry.get("reg") or _as_dict(entry.get("meta")).get("originalId")
    has_car_shape = any(k in entry for k in ("make", "model", "price", "mileage", "source_page"))
    return bool(has_identity and has_car_shape)


_WINDOWS_RESERVED_FILENAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    "com1",
    "com2",
    "com3",
    "com4",
    "com5",
    "com6",
    "com7",
    "com8",
    "com9",
    "lpt1",
    "lpt2",
    "lpt3",
    "lpt4",
    "lpt5",
    "lpt6",
    "lpt7",
    "lpt8",
    "lpt9",
}


def parse_price(price_str: Any, fallback: Any = None) -> Optional[int]:
    if (price_str is None or str(price_str).strip() == "") and fallback is not None:
        price_str = fallback
    if isinstance(price_str, (int, float)):
        return int(round(float(price_str)))
    s = re.sub(r"[^0-9.]", "", str(price_str or ""))
    if s:
        try:
            return int(round(float(s)))
        except Exception:
            pass
    if isinstance(fallback, (int, float)):
        return int(round(float(fallback)))
    return None


def parse_mileage_from_badges(badges: Any) -> Optional[int]:
    if not isinstance(badges, list):
        return None
    for badge in badges:
        if not badge:
            continue
        if isinstance(badge, str):
            m = re.sub(r"[^0-9]", "", badge)
            if m:
                return int(m)
            continue
        b = _as_dict(badge)
        if not (b.get("type") or b.get("displayText") or b.get("name")):
            continue
        text = str(b.get("displayText") or b.get("name") or "")
        if b.get("type") == "MILEAGE" and text:
            m = re.sub(r"[^0-9]", "", text)
            return int(m) if m else None
        m2 = re.sub(r"[^0-9]", "", text)
        if m2 and len(m2) >= 3:
            return int(m2)
    return None


def parse_year_from_badges(badges: Any) -> Optional[int]:
    if not isinstance(badges, list):
        return None
    for badge in badges:
        b = _as_dict(badge)
        if not b:
            continue
        if b.get("type") == "REGISTERED_YEAR" and b.get("displayText"):
            m = re.search(r"(19|20)\d{2}", str(b.get("displayText")))
            if m:
                return int(m.group(0))
    return None


def parse_doors_from_subtitle(sub: Any) -> Optional[int]:
    if not sub:
        return None
    m = re.search(r"(\d)dr", str(sub), flags=re.IGNORECASE)
    return int(m.group(1)) if m else None


def normalize_image(url: Any) -> Any:
    if not url:
        return url
    s = str(url)
    if "{resize}" in s:
        return s
    return re.sub(r"(/media/)[^/]+/", r"\1{resize}/", s)


def derive_features(sub_title: Any, badges: Any) -> List[str]:
    features: List[str] = []
    if sub_title:
        parts = [p.strip() for p in re.split(r"[,()]+", str(sub_title)) if p and p.strip()]
        for part in parts:
            if part not in features:
                features.append(part)
    if isinstance(badges, list):
        for badge in badges:
            b = _as_dict(badge)
            text = b.get("displayText") if b else None
            if text and text not in features:
                features.append(str(text))
    return features[:8]


def detect_fuel_and_trans(texts: Any) -> Dict[str, str]:
    if isinstance(texts, list):
        joined = " | ".join(str(t or "") for t in texts).lower()
    else:
        joined = str(texts or "").lower()

    fuel = ""
    if re.search(r"diesel|tdi|dci|tci", joined):
        fuel = "Diesel"
    elif re.search(r"petrol|gasoline|petrol\b", joined):
        fuel = "Petrol"
    elif re.search(r"electric|ev|battery|tesla", joined):
        fuel = "Electric"
    elif re.search(r"hybrid|phev|plug-in hybrid|plug in hybrid", joined):
        fuel = "Hybrid"

    trans = ""
    if re.search(r"automatic|auto|g-tronic|dsg|cv(t)?\b|multitronic", joined):
        trans = "Automatic"
    elif re.search(r"manual|manual\b|mt\b", joined):
        trans = "Manual"

    return {"fuel": fuel, "trans": trans}


def _to_title_case(value: Any) -> Any:
    if not value:
        return value
    return " ".join(word[:1].upper() + word[1:] for word in str(value).lower().split())


def _normalize_engine_capacity(engine_capacity: Any) -> Tuple[Any, Optional[float]]:
    if engine_capacity is None:
        return None, None

    engine_capacity_litres: Optional[float] = None
    if isinstance(engine_capacity, (int, float)):
        engine_capacity_litres = float(engine_capacity)
    else:
        s = str(engine_capacity)
        m_cc = re.search(r"([0-9]{3,5})\s*cc", s, flags=re.IGNORECASE)
        m_l = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*l", s, flags=re.IGNORECASE)
        m_num = re.search(r"([0-9]+(?:\.[0-9]+)?)", s)
        if m_l:
            engine_capacity_litres = float(m_l.group(1))
        elif m_cc:
            cc = int(m_cc.group(1))
            engine_capacity_litres = round(cc / 10) / 100
        elif m_num:
            n = float(m_num.group(1))
            if n >= 1000:
                engine_capacity_litres = round((n / 1000) * 10) / 10
            else:
                engine_capacity_litres = round(n * 10) / 10

    normalized = None
    if engine_capacity_litres is not None:
        v = round(engine_capacity_litres * 10) / 10
        normalized = f"{v:g}L"
    elif engine_capacity is not None:
        normalized = str(engine_capacity)
    return normalized, engine_capacity_litres


def map_entry(item: Any) -> Dict[str, Any]:
    advert = _as_dict(item)
    if _looks_like_inventory_entry(advert):
        return advert

    payload = _as_dict(advert.get("payload")) or advert
    advert_tracking_data = _as_dict(payload.get("advertTrackingData"))
    adv_ctx = _as_dict(advert_tracking_data.get("advertContext")) or _as_dict(
        _as_dict(advert.get("trackingContext")).get("advertContext")
    )
    vehicle_ctx = _as_dict(advert_tracking_data.get("vehicleContext"))

    heading = _as_dict(payload.get("heading"))
    price_breakdown = _as_dict(heading.get("priceBreakdown"))
    heading_price = _as_dict(price_breakdown.get("price")).get("price")
    price_numeric = parse_price(heading_price or advert.get("price") or adv_ctx.get("price"), adv_ctx.get("price"))

    badges = heading.get("headingPills") or heading.get("badges") or payload.get("badges") or advert.get("badges") or []

    mileage = adv_ctx.get("mileage") or parse_mileage_from_badges(badges) or None
    year = adv_ctx.get("year") or parse_year_from_badges(badges) or None

    doors = None
    if vehicle_ctx.get("numberOfDoors") is not None:
        try:
            doors = int(vehicle_ctx.get("numberOfDoors"))
        except Exception:
            doors = None

    key_spec = payload.get("keySpecification")
    if doors is None and isinstance(key_spec, list):
        for spec in key_spec:
            s = _as_dict(spec)
            name_blob = " ".join(
                str(s.get(k) or "")
                for k in ("name", "key", "label", "displayName")
            ).lower()
            if "door" in name_blob and s.get("value"):
                digits = re.sub(r"[^0-9]", "", str(s.get("value")))
                if digits:
                    doors = int(digits)
                    break

    if doors is None:
        doors = parse_doors_from_subtitle(heading.get("subtitle") or advert.get("subTitle"))

    owners: Any = None
    if isinstance(key_spec, list):
        for spec in key_spec:
            s = _as_dict(spec)
            key_name = str(s.get("label") or s.get("key") or s.get("name") or "").lower()
            if "owner" in key_name and s.get("value") is not None:
                owners = str(s.get("value")).strip()
                break
    if owners is None:
        owners = adv_ctx.get("owners")
    if owners is None:
        owners = vehicle_ctx.get("owners")

    body_type = vehicle_ctx.get("bodyType") or adv_ctx.get("bodyType") or None
    if not body_type and isinstance(key_spec, list):
        for spec in key_spec:
            s = _as_dict(spec)
            key_name = str(s.get("label") or s.get("key") or s.get("name") or "").lower()
            if "body" in key_name and s.get("value"):
                body_type = str(s.get("value")).strip()
                break

    engine_capacity: Any = vehicle_ctx.get("standardEngineSizeLitres") or adv_ctx.get("standardEngineSizeLitres")
    if engine_capacity is None and isinstance(key_spec, list):
        for spec in key_spec:
            s = _as_dict(spec)
            key_name = str(s.get("label") or s.get("key") or s.get("name") or "").lower()
            if "engine" in key_name and s.get("value"):
                engine_capacity = str(s.get("value")).strip()
                break

    if isinstance(owners, str):
        digits = re.sub(r"[^0-9]", "", owners)
        owners = int(digits) if digits else owners
    if isinstance(owners, float) and owners != owners:
        owners = None

    if body_type:
        body_type = _to_title_case(body_type)

    engine_capacity_norm, engine_capacity_litres = _normalize_engine_capacity(engine_capacity)

    images: List[Any] = []
    gallery = _as_dict(payload.get("gallery"))
    gallery_images = gallery.get("images")
    if isinstance(gallery_images, list):
        for img in gallery_images:
            i = _as_dict(img)
            raw = i.get("url") or i.get("file") or i.get("path") or img
            if raw:
                images.append(normalize_image(raw))
    elif isinstance(advert.get("images"), list):
        images = [normalize_image(x) for x in advert.get("images") if x]

    description = None
    description_obj = _as_dict(payload.get("description"))
    desc_text = description_obj.get("text")
    if isinstance(desc_text, list):
        description = " ".join(str(x) for x in desc_text if x is not None)
    elif isinstance(desc_text, str):
        description = desc_text
    if not description:
        description = advert.get("description") or advert.get("attentionGrabber") or None

    make = adv_ctx.get("make")
    model = adv_ctx.get("model")
    title = heading.get("title") or advert.get("title") or None
    final_make = make or ((title.split(" ")[0]) if title else None)
    final_model = model or (" ".join(title.split(" ")[1:]) if title else None)

    color = vehicle_ctx.get("colour") or adv_ctx.get("colour") or None
    fuel = vehicle_ctx.get("fuelType") or adv_ctx.get("fuel") or ""
    trans = vehicle_ctx.get("transmission") or adv_ctx.get("transmission") or ""
    if not fuel or not trans:
        badge_text = ""
        if isinstance(badges, list):
            badge_text = " | ".join(str(_as_dict(b).get("displayText") or _as_dict(b).get("name") or b or "") for b in badges)
        detected = detect_fuel_and_trans([heading.get("subtitle") or advert.get("subTitle") or "", title or "", badge_text])
        if not fuel and detected.get("fuel"):
            fuel = detected.get("fuel") or ""
        if not trans and detected.get("trans"):
            trans = detected.get("trans") or ""

    features_list: List[str] = []
    fwd = _as_dict(payload.get("featuresWithDisclaimer"))
    fwd_features = fwd.get("features")
    if isinstance(fwd_features, list) and fwd_features:
        for feature in fwd_features:
            if not feature:
                continue
            if isinstance(feature, str):
                features_list.append(feature)
                continue
            f = _as_dict(feature)
            label = f.get("feature") or f.get("label") or f.get("text") or f.get("name") or f.get("title")
            if label:
                features_list.append(str(label))
    else:
        features_list = derive_features(heading.get("subtitle") or advert.get("subTitle"), badges)

    mapped = {
        "reg": advert.get("registration") or advert.get("advertId") or payload.get("id") or None,
        "source_page": advert.get("source_page") or None,
        "make": final_make,
        "model": final_model,
        "year": year,
        "price": price_numeric,
        "mileage": mileage,
        "trans": trans or "",
        "fuel": fuel or "",
        "image": images[0] if images else None,
        "images": images,
        "description": description,
        "features": features_list,
        "subTitle": _as_dict(payload.get("keyInformation")).get("subTitle")
        or heading.get("subtitle")
        or advert.get("subTitle")
        or None,
        "specs": payload.get("specs") if payload.get("specs") is not None else None,
        "finance": payload.get("finance") if payload.get("finance") is not None else None,
        "color": color,
        "doors": doors,
        "owners": owners,
        "bodyType": body_type,
        "engineCapacity": engine_capacity_norm or engine_capacity,
        "engineCapacityLitres": engine_capacity_litres,
        "contact": payload.get("contactDetails") or payload.get("seller") or advert.get("contact") or None,
        "meta": {
            "originalId": advert.get("advertId") or payload.get("id") or None
        },
    }
    return mapped


def _inventory_key(item: Any) -> str:
    entry = _as_dict(item)
    meta = _as_dict(entry.get("meta"))
    original_id = meta.get("originalId") or entry.get("reg")
    source_page = entry.get("source_page")
    if original_id:
        return f"id:{original_id}"
    if source_page:
        return f"source:{source_page}"
    try:
        return "json:" + json.dumps(entry, ensure_ascii=False, sort_keys=True)
    except Exception:
        return "repr:" + repr(entry)


def _dedupe_inventory(items: List[Any]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for item in items:
        key = _inventory_key(item)
        if key in seen:
            continue
        seen.add(key)
        out.append(_as_dict(item))
    return out


def _advertiser_name(item: Dict[str, Any]) -> str:
    contact = _as_dict(item.get("contact"))
    finance = _as_dict(item.get("finance"))
    names = [
        contact.get("advertiserName"),
        contact.get("tradingName"),
        finance.get("tradingName"),
        contact.get("name"),
    ]
    for name in names:
        if name and str(name).strip():
            return str(name).strip()
    return "unknown-advertiser"


def _sanitize_filename(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9 _-]+", "", str(name or "").strip())
    slug = re.sub(r"\s+", "_", slug)
    slug = re.sub(r"_+", "_", slug)
    slug = slug.strip("._-").lower()
    if not slug:
        slug = "unknown-advertiser"
    if slug in _WINDOWS_RESERVED_FILENAMES:
        slug = f"dealer_{slug}"
    return slug


def _read_json_array(path: Path) -> List[Any]:
    if not path.exists():
        return []
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def transform_payload_file(
    data_path: Path,
    out_path: Path,
    append: bool = True,
) -> Tuple[int, int]:
    raw_entries = _read_json_array(data_path)
    mapped = [map_entry(item) for item in raw_entries]

    existing: List[Any] = []
    if append:
        existing = _read_json_array(out_path)

    merged = _dedupe_inventory(existing + mapped)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(mapped), len(merged)


def transform_payload_file_by_advertiser(
    data_path: Path,
    out_dir: Path,
    append: bool = True,
) -> Dict[str, Dict[str, Any]]:
    raw_entries = _read_json_array(data_path)
    mapped = [map_entry(item) for item in raw_entries]

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for entry in mapped:
        advertiser = _advertiser_name(entry)
        key = _sanitize_filename(advertiser)
        grouped.setdefault(key, []).append(entry)

    out_dir.mkdir(parents=True, exist_ok=True)
    summary: Dict[str, Dict[str, Any]] = {}
    for advertiser_key, rows in grouped.items():
        file_path = out_dir / f"{advertiser_key}.json"
        existing: List[Any] = _read_json_array(file_path) if append else []
        merged = _dedupe_inventory(existing + rows)
        file_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        summary[advertiser_key] = {
            "path": str(file_path),
            "added": len(rows),
            "total": len(merged),
        }

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Transform scraped product payloads into per-advertiser inventory records.")
    parser.add_argument(
        "--input",
        default=str(Path("data") / "product_payloads.json"),
        help="Input JSON array of product payloads",
    )
    parser.add_argument(
        "--output",
        default=str(Path("data") / "inventories"),
        help="Output directory for per-advertiser inventory JSON files",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Replace advertiser inventory files instead of appending/merging into existing entries",
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)
    if out_path.suffix.lower() == ".json":
        out_dir = out_path.parent / out_path.stem
    else:
        out_dir = out_path
    summary = transform_payload_file_by_advertiser(in_path, out_dir, append=not bool(args.replace))
    total_files = len(summary)
    total_items = sum(int(v.get("total", 0)) for v in summary.values())
    print(f"Transformed into {total_files} advertiser inventory file(s) at {out_dir} (total items={total_items})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
