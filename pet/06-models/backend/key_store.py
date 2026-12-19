"""Windows 用户级 DPAPI。密钥和迁移备份均不放在项目中。"""
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import tempfile

_PRIVATE = Path(os.environ["LOCALAPPDATA"]) / "FeiyuePet" / "secrets"
KEY_PATH = _PRIVATE / "deepseek.dpapi"


class Blob(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("ptr", ct.POINTER(ct.c_ubyte))]


_crypt = ct.WinDLL("crypt32", use_last_error=True)
_kernel = ct.WinDLL("kernel32", use_last_error=True)
_kernel.LocalFree.argtypes = [ct.c_void_p]
_kernel.LocalFree.restype = ct.c_void_p
for func in (_crypt.CryptProtectData, _crypt.CryptUnprotectData):
    func.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.POINTER(Blob),
                     ct.c_void_p, ct.c_void_p, wt.DWORD, ct.POINTER(Blob)]
    func.restype = wt.BOOL


def _convert(payload, protect):
    buf = (ct.c_ubyte * len(payload)).from_buffer_copy(payload)
    src = Blob(len(payload), buf)
    dst = Blob()
    fn = _crypt.CryptProtectData if protect else _crypt.CryptUnprotectData
    # CRYPTPROTECT_UI_FORBIDDEN, restricted to the current Windows user.
    if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(dst.ptr, dst.size)
    finally:
        _kernel.LocalFree(dst.ptr)


def atomic_write(path, payload):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save_protected(path, data):
    encrypted = _convert(data, True)
    if _convert(encrypted, False) != data:
        raise OSError("Windows 加密校验未通过")
    atomic_write(path, encrypted)


def read_key():
    if not KEY_PATH.exists():
        return ""
    return _convert(KEY_PATH.read_bytes(), False).decode("utf-8")


def write_key(value):
    value = value.strip()
    if not value:
        raise ValueError("空密钥不能覆盖已有密钥")
    save_protected(KEY_PATH, value.encode("utf-8"))


def migrate(config_path):
    """先保护原始配置并验证，再清理旧明文。只在本机迁移时运行。"""
    import json
    original = config_path.read_bytes()
    data = json.loads(original.decode("utf-8-sig"))
    key = data["deepseek"].pop("api_key", "").strip()
    if not key:
        return
    if read_key() not in ("", key):
        raise RuntimeError("已存在不同的加密凭据，未执行覆盖")
    backup = _PRIVATE / "config-pre-migration.dpapi"
    if not backup.exists():
        save_protected(backup, original)
    if _convert(backup.read_bytes(), False) != original:
        raise RuntimeError("旧配置备份校验失败，未更改配置")
    write_key(key)
    if read_key() != key:
        raise RuntimeError("密钥验证失败，未更改配置")
    if config_path.read_bytes() != original:
        raise RuntimeError("配置已发生变化，未执行覆盖")
    atomic_write(config_path, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

