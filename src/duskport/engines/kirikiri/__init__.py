"""Kirikiri2 / KAG3 适配器包。"""

from .adapter import KirikiriAdapter
from .xp3 import EncryptedXP3Error, XP3Archive, XP3Error, is_xp3_file

__all__ = ["EncryptedXP3Error", "KirikiriAdapter", "XP3Archive", "XP3Error", "is_xp3_file"]
