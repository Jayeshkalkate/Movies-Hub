#!/usr/bin/env python3
"""Split a large media file into ordered raw-binary parts for Telegram upload.

The output parts can be concatenated byte-for-byte, in order, to reconstruct the
original file. The script streams fixed-size blocks and never loads the source
file into memory.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

COPY_BUFFER_SIZE = 8 * 1024 * 1024
DEFAULT_PART_SIZE_MIB = 1800


def split_file(source: Path, part_size: int, overwrite: bool = False) -> list[Path]:
    if not source.is_file():
        raise FileNotFoundError(f"Source file does not exist: {source}")
    if part_size <= 0:
        raise ValueError("Part size must be greater than zero.")

    outputs: list[Path] = []
    part_number = 0
    with source.open("rb") as input_file:
        while True:
            output_path = source.with_name(f"{source.name}.chunk-{part_number:03d}.part")
            if output_path.exists() and not overwrite:
                raise FileExistsError(
                    f"Output already exists: {output_path}. Use --overwrite to replace it."
                )

            bytes_written = 0
            temporary_path = output_path.with_name(output_path.name + ".tmp")
            try:
                with temporary_path.open("wb") as output_file:
                    while bytes_written < part_size:
                        block = input_file.read(min(COPY_BUFFER_SIZE, part_size - bytes_written))
                        if not block:
                            break
                        output_file.write(block)
                        bytes_written += len(block)
                    output_file.flush()
                    os.fsync(output_file.fileno())
                if bytes_written == 0:
                    temporary_path.unlink(missing_ok=True)
                    break
                os.replace(temporary_path, output_path)
                outputs.append(output_path)
                part_number += 1
                print(f"{output_path.name}\t{bytes_written:,} bytes")
            except Exception:
                temporary_path.unlink(missing_ok=True)
                raise

    if not outputs:
        raise ValueError("Source file is empty; there are no parts to upload.")
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original media file to split")
    parser.add_argument(
        "--part-size-mib",
        type=int,
        default=DEFAULT_PART_SIZE_MIB,
        help=f"Maximum size of each raw part in MiB (default: {DEFAULT_PART_SIZE_MIB})",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing chunk files with the same output names",
    )
    args = parser.parse_args()

    try:
        outputs = split_file(
            args.source.expanduser().resolve(),
            args.part_size_mib * 1024 * 1024,
            overwrite=args.overwrite,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(f"Created {len(outputs)} part(s). Upload every part in filename order.")
    print("Do not re-encode or recompress the parts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
