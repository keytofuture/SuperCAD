# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Validate the local evidence for a completed visual review. No CAD I/O."""
import hashlib
from pathlib import Path


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _check_file(base, name, digest, image=False):
    if not _text(name) or not _text(digest):
        return '缺文件名或 SHA256'
    path = base / name
    try:
        sha = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                sha.update(block)
            if not stream.tell() or sha.hexdigest() != digest.lower():
                return f'{name} 为空或与受检版本不符，须复查'
            if image:
                from PIL import Image
                stream.seek(0)
                with Image.open(stream) as shot:
                    shot.load()
    except ImportError:
        return '需要 Pillow 解码截图'
    except (OSError, ValueError, SyntaxError) as exc:
        return f'{name} 无法读取或解码，{exc}'


def audit_closeups(manifest, base_dir):
    """Check required locations and hashes, leaving visual judgment to the reviewer."""
    review = manifest.get('closeups') if isinstance(manifest, dict) else None
    if not isinstance(review, dict):
        return ['缺交付前局部放大检查 closeups']
    base, errors = Path(base_dir), []
    files = review.get('files')
    if not isinstance(files, dict) or not files:
        errors.append('局部放大检查未绑定受检图纸')
    else:
        for name, digest in files.items():
            error = _check_file(base, name, digest)
            if error:
                errors.append(error)
    plan = review.get('plan')
    rooms = manifest.get('rooms', {})
    room_plan = rooms.get('plan', {}) if isinstance(rooms, dict) else None
    if (not isinstance(plan, list) or not isinstance(room_plan, dict)
            or not all(_text(k) for k in [*plan, *room_plan])):
        return errors + ['局部放大检查范围格式无效']
    required = set(plan).union(room_plan)
    if not required:
        errors.append('未列应放大检查的部位')
    observed = review.get('observed')
    if not isinstance(observed, dict):
        return errors + ['缺局部放大检查记录']
    for zone in sorted(required - observed.keys()):
        errors.append(f'{zone} 漏做局部放大检查')
    for zone, item in observed.items():
        if not _text(zone) or not isinstance(item, dict):
            errors.append(f'{zone} 局部放大记录无效')
            continue
        if item.get('ok') is not True or not _text(item.get('finding')):
            errors.append(f'{zone} 缺看图结论或未通过复查')
        error = _check_file(base, item.get('shot'), item.get('sha256'), image=True)
        if error:
            errors.append(f'{zone} 局部图证 {error}')
    return errors
