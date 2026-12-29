"""python.exe'nin bir kopyasını, manifestine activeCodePage=UTF-8 ekleyerek oluşturur."""
import ctypes, shutil, sys
from ctypes import wintypes as w
k = ctypes.WinDLL("kernel32", use_last_error=True)
k.LoadLibraryExW.restype = w.HMODULE
k.FindResourceW.restype = w.HRSRC; k.FindResourceW.argtypes = [w.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
k.LoadResource.restype = w.HGLOBAL; k.LoadResource.argtypes = [w.HMODULE, w.HRSRC]
k.LockResource.restype = ctypes.c_void_p; k.LockResource.argtypes = [w.HGLOBAL]
k.SizeofResource.argtypes = [w.HMODULE, w.HRSRC]
k.BeginUpdateResourceW.restype = w.HANDLE
k.EndUpdateResourceW.argtypes = [w.HANDLE, w.BOOL]
k.UpdateResourceW.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_void_p, w.DWORD]
kaynak, hedef = sys.argv[1], sys.argv[2]
h = k.LoadLibraryExW(kaynak, None, 2)  # LOAD_LIBRARY_AS_DATAFILE
r = k.FindResourceW(h, 1, 24)  # RT_MANIFEST, id 1
veri = ctypes.string_at(k.LockResource(k.LoadResource(h, r)), k.SizeofResource(h, r)).decode("utf-8")
k.FreeLibrary.argtypes = [w.HMODULE]; k.FreeLibrary(h)
ek = '<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>'
if "activeCodePage" not in veri:
    if "</windowsSettings>" in veri:
        veri = veri.replace("</windowsSettings>", ek + "</windowsSettings>", 1)
    else:
        veri = veri.replace("</assembly>", '<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>'
                            + ek + "</windowsSettings></application></assembly>")
shutil.copyfile(kaynak, hedef)
b = veri.encode("utf-8")
u = k.BeginUpdateResourceW(hedef, False)
assert k.UpdateResourceW(u, 24, 1, 0, b, len(b)), ctypes.get_last_error()
assert k.EndUpdateResourceW(u, False), ctypes.get_last_error()
print(veri)
