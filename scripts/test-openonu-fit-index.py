#!/usr/bin/env python3
"""Regression for the real mkimage header syntax from actual FIT artifacts."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("fit_index", Path(__file__).with_name("openonu-fit-index.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
# Exact kernel/fdt/rootfs image-header syntax used by the accepted FIT.
HEADERS = " Image 0 (kernel-1)\n Image 1 (fdt-1)\n Image 2 (rootfs-1)\n"

class TestIndex(unittest.TestCase):
    def test_real_headers(self):
        for k, index in zip(mod.KINDS, range(3)):
            self.assertEqual(mod.resolve(HEADERS, k), index)
    def test_at_name_and_multidigit(self):
        s = HEADERS.replace("kernel-1", "kernel@1").replace("Image 0", "Image 10")
        self.assertEqual(mod.resolve(s, "kernel"), 10)
    def test_missing_each(self):
        for kind in mod.KINDS:
            s = "\n".join(x for x in HEADERS.splitlines() if kind not in x)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                mod.resolve(s, "kernel")
    def test_duplicate_each(self):
        for kind in mod.KINDS:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                mod.resolve(HEADERS + f" Image 3 ({kind}-2)\n", kind)
    def test_duplicate_index(self):
        with self.assertRaises(ValueError):
            mod.resolve(HEADERS + " Image 0 (other-1)\n", "kernel")
    def test_duplicate_name(self):
        with self.assertRaises(ValueError):
            mod.resolve(HEADERS + " Image 3 (kernel-1)\n", "kernel")
    def test_non_numeric_and_malformed(self):
        for bad in (" Image NaN (kernel-2)", " Image 3 (kernel-2", " Image 3 (fdt-2) garbage"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                mod.resolve(HEADERS + bad, "kernel")
    def test_ignores_other_lines(self):
        self.assertEqual(mod.resolve("FIT description: x\n" + HEADERS + "  Kernel: kernel-1\n", "rootfs"), 2)

if __name__ == "__main__":
    unittest.main()
