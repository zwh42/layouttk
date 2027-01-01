"""Regression tests for the release binary dependency checks."""

import unittest

from check_native_deps import imports


class NativeDependencies(unittest.TestCase):
    def test_inspection_must_succeed(self):
        for host in ("linux", "darwin", "win32"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                imports(host, "")

    def test_musl_static_and_static_pie(self):
        for listing in ("There is no dynamic section in this file.", "  DYNAMIC 0x0000"):
            self.assertEqual(imports("linux", "Program Headers:\n" + listing), [])
        for listing in (" INTERP 0x0000", " 0x1 (NEEDED) Shared library: [libz.so.1]"):
            with self.subTest(listing=listing), self.assertRaises(ValueError):
                imports("linux", "Program Headers:\n" + listing)

    def test_macos_all_slices(self):
        listing = ("layouttk (architecture arm64):\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)\n"
                   "layouttk (architecture x86_64):\n\t/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation\n")
        self.assertEqual(len(imports("darwin", listing)), 2)
        for lib in ("/opt/homebrew/opt/llhttp/lib/libllhttp.9.5.dylib", "@rpath/libpng.dylib"):
            with self.subTest(lib=lib), self.assertRaises(ValueError):
                imports("darwin", listing + "\t" + lib + "\n")

    def test_windows_static_crt(self):
        listing = "Image has the following dependencies:\n    KERNEL32.dll\n    api-ms-win-core-synch-l1-2-0.dll\n"
        self.assertEqual(len(imports("win32", listing)), 2)
        for dll in ("VCRUNTIME140.dll", "MSVCP140.dll", "libpng16.dll", "python311.dll"):
            with self.subTest(dll=dll), self.assertRaises(ValueError):
                imports("win32", listing + "    " + dll + "\n")


if __name__ == "__main__":
    unittest.main()
