# MIT License
# 
# Copyright (c) 2024 ysfchn / Yusuf Cihan
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
# 
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

from argparse import ArgumentParser, BooleanOptionalAction
from pathlib import Path
from typing import Literal, Union, cast
from typing_extensions import Optional
from dymo_bluetooth.bluetooth import Printer, discover_printers, create_code_128, create_image
import sys
import asyncio
import os

async def print_image(
    input_file: Path, 
    max_timeout: int, 
    stretch_factor: int, 
    use_dither: bool,
    ensure_mac: bool,
    padding: int,
    reverse: bool,
    is_preview: Union[None, Literal["large", "small"]],
    barcode: Optional[str],
    address: Optional[str] = None
):
    if barcode:
        canvas = create_code_128(barcode)
    else:
        canvas = create_image(input_file, dither = use_dither)
    if stretch_factor != 1:
        canvas = canvas.stretch(factor = stretch_factor)
    if padding != 0:
        canvas = canvas.fill(padding, padding)
    if reverse:
        canvas = canvas.revert()

    if is_preview:
        print(canvas.text(False if is_preview == "large" else True))
        exit(0)

    print(f"Image size: {canvas.size}", file = sys.stderr)
    if address:
        print(f"Connecting directly to printer at {address}...", file = sys.stderr)
        printer = Printer(address, timeout = max_timeout)
    else:
        print(f"Searching for nearby printers to print (timeout: {max_timeout})...", file = sys.stderr)
        printers = await discover_printers(max_timeout, ensure_mac)
        if not printers:
            print("Couldn't find any printers, is the printer online?", file = sys.stderr)
            exit(1)
        printer = printers[0]
        print(f"Found: {printer.address}", file = sys.stderr)
    await printer.connect()
    print("Printing...", file = sys.stderr)
    result = await printer.print(canvas)
    print(f"Result: {result.name} ({result.value})", file = sys.stderr)
    await printer.disconnect()


def main():
    module_name = cast(str, sys.modules[__name__].__file__).split(os.sep)[-2]
    args = ArgumentParser(
        prog = f"python -m {module_name}",
        description = (
            "Print monochrome labels with DYMO LetraTag LT-200B label printer over Bluetooth. "
            "If executed without --preview, it will search for a printer nearby and automatically "
            "start printing the image."
        )
    )
    args.add_argument(
        "image", 
        help = (
            "Image file to print. Can be any type of image that is supported by Pillow. "
            "Must be 30 pixels in height, otherwise it will be cropped out."
        ), 
        type = Path, 
        metavar = "IMAGE",
        nargs='?',
        default=os.getcwd()
    )
    args.add_argument(
        "--address",
        default = None,
        type = str,
        help = (
            "Bluetooth MAC address (or UUID on macOS) of a specific printer to connect to "
            "directly, skipping the full discovery scan."
        )
    )
    args.add_argument(
        "--ensure-mac", 
        default = False, 
        action = "store_true",
        help = (
            "Also ensures the MAC address does match with the pre-defined MAC prefixes when "
            "searching for a printer. Otherwise it will only search for printers by "
            "looking for service UUID and its Bluetooth name."
        )
    )
    args.add_argument(
        "--timeout", 
        default = 5, 
        type = int, 
        help = "Maximum timeout in seconds to search for printers."
    )
    args.add_argument(
        "--dither", 
        default = True, 
        action = BooleanOptionalAction,
        help = (
            "Use or don't use Floyd-Steinberg dithering provided by Pillow when converting "
            "the image to a monochrome image."
        )
    )
    args.add_argument(
        "--stretch", 
        default = 2, 
        type = int,
        help = (
            "Stretch the image N times. Default is 2 (as-is in the mobile app), otherwise "
            "the printed label will become too thin to actually read."
        )
    )
    args.add_argument(
        "--padding", 
        default = 0, 
        type = int,
        help = (
            "Adds N blank width in both sides of the image, leaving the content in the center. "
            "So the output width will be ((N * 2) + image width)."
        )
    )
    args.add_argument(
        "--reverse",
        action = "store_true",
        help = (
            "Flip the image in color (black becomes white, white becomes black)."
        )
    )
    args.add_argument(
        "--preview",
        const = "small",
        nargs = "?",
        choices = ("large", "small"),
        help = (
            "Don't actually print anything, just print the image in the console with all settings "
            "applied to it. The default is 'small', which is the recommended option."
        )
    )
    barcode_writer_installed = False
    try:
        from barcode import Code128 # type: ignore
        from barcode.writer import ImageWriter # type: ignore
        barcode_writer_installed = True
        args.add_argument(
            "--barcode",
            type = str,
            help = (
                "Create barcode from the passed data. When using this option, no image file "
                "needs to be selected."
            )
        )
    except ModuleNotFoundError:
        pass
    parsed = args.parse_args()
    input_file = cast(Path, parsed.image).absolute()
    max_timeout = cast(int, parsed.timeout)
    stretch_factor = cast(int, parsed.stretch)
    use_dither = cast(bool, parsed.dither)
    ensure_mac = cast(bool, parsed.ensure_mac)
    padding = cast(int, parsed.padding)
    reverse = cast(bool, parsed.reverse)
    barcode = cast(str, parsed.barcode) if barcode_writer_installed else None
    is_preview = cast(Union[None, Literal["large", "small"]], parsed.preview)
    address = cast(Optional[str], parsed.address)

    if not input_file.exists() and not barcode:
        print(f"Input file doesn't exists: {input_file.as_posix()}", file = sys.stderr)
        exit(1)
    if input_file.is_dir() and not barcode:
        print(f"Input file can't be a directory: {input_file.as_posix()}", file = sys.stderr)
        exit(1)

    asyncio.run(print_image(
        input_file, 
        max_timeout, 
        stretch_factor, 
        use_dither,
        ensure_mac,
        padding,
        reverse,
        is_preview,
        barcode,
        address
    ))


if __name__ == "__main__":
    main()
