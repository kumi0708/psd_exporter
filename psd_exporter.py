#!/usr/bin/env python3
"""PSD layer exporter — generates per-layer PNGs and screen.json for Qt."""

import argparse
import json
import re
import sys
from pathlib import Path

from psd_tools import PSDImage


def sanitize_name(name: str) -> str:
    name = name.replace(' ', '_')
    name = re.sub(r'[/\\:*?"<>|]', '_', name)
    name = re.sub(r'[^\w]', '_', name)
    name = re.sub(r'_+', '_', name)
    name = name.strip('_').lower()
    return name or 'layer'


def sanitize_dirname(name: str) -> str:
    """Sanitize group name for use as a folder name, preserving original case."""
    name = name.replace(' ', '_')
    name = re.sub(r'[/\\:*?"<>|]', '_', name)
    name = re.sub(r'_+', '_', name)
    return name.strip('_') or 'group'


def unique_name(base: str, used: set) -> str:
    if base not in used:
        used.add(base)
        return base
    counter = 1
    while True:
        candidate = f"{base}_{counter:03d}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        counter += 1


def collect_layers(layers, include_hidden: bool, flatten_groups: bool, group_name=None):
    """Yield (layer, group_name) in bottom-to-top order for all exportable layers."""
    result = []
    # PSD stores layers top-to-bottom; reverse to get bottom-to-top order
    for layer in reversed(layers):
        if not include_hidden and not layer.is_visible():
            continue
        if layer.is_group():
            if flatten_groups:
                if layer.width > 0 and layer.height > 0:
                    result.append((layer, group_name))
            else:
                result.extend(
                    collect_layers(layer, include_hidden, flatten_groups, layer.name)
                )
        else:
            if layer.width > 0 and layer.height > 0:
                result.append((layer, group_name))
    return result


def export_psd(psd_path: Path, out_path: Path, screen_name: str,
               include_hidden: bool, flatten_groups: bool):
    print(f"Opening: {psd_path}")
    psd = PSDImage.open(str(psd_path))

    out_path.mkdir(parents=True, exist_ok=True)

    flat_layers = collect_layers(psd, include_hidden, flatten_groups)

    used_names: set = set()
    json_layers = []

    for layer, group_name in flat_layers:
        base_id = sanitize_name(layer.name)
        layer_id = unique_name(base_id, used_names)
        png_name = f"{layer_id}.png"

        # グループがあればサブフォルダに保存
        if group_name:
            folder = sanitize_dirname(group_name)
            save_dir = out_path / folder
            save_dir.mkdir(exist_ok=True)
            png_path = save_dir / png_name
            src = f"{folder}/{png_name}"
        else:
            png_path = out_path / png_name
            src = png_name

        try:
            img = layer.composite()
            if img is None:
                print(f"  Skipping (no composite): {layer.name}")
                continue
            img.save(str(png_path))
        except Exception as e:
            print(f"  Warning: skipping '{layer.name}': {e}", file=sys.stderr)
            continue

        x = layer.left
        y = layer.top
        w = layer.width
        h = layer.height

        json_layers.append({
            "id": layer_id,
            "group": group_name,
            "type": "image",
            "src": src,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "visible": layer.is_visible(),
        })
        print(f"  {src}  pos=({x}, {y})  size={w}x{h}")

    screen_data = {
        "name": screen_name,
        "canvas": {"width": psd.width, "height": psd.height},
        "layers": json_layers,
    }

    json_path = out_path / "screen.json"
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(screen_data, f, ensure_ascii=False, indent=2)

    print(f"\nExported {len(json_layers)} layer(s) → {out_path}")
    print(f"screen.json: {json_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Export PSD layers as PNGs with screen.json for Qt."
    )
    parser.add_argument("input", help="Input .psd file")
    parser.add_argument("--out", required=True, metavar="DIR", help="Output root directory")
    parser.add_argument("--name", required=True, help="Screen name (output subfolder)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing output folder")
    parser.add_argument("--include-hidden", action="store_true", help="Export hidden layers too")
    parser.add_argument(
        "--flatten-groups", action="store_true",
        help="Composite each group into a single image instead of individual layers",
    )
    args = parser.parse_args()

    psd_path = Path(args.input)
    if not psd_path.is_file():
        print(f"Error: file not found: {psd_path}", file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.out) / args.name
    if out_path.exists() and not args.overwrite:
        print(f"Error: output folder already exists: {out_path}", file=sys.stderr)
        print("Use --overwrite to overwrite.", file=sys.stderr)
        sys.exit(1)

    export_psd(psd_path, out_path, args.name, args.include_hidden, args.flatten_groups)


if __name__ == "__main__":
    main()
