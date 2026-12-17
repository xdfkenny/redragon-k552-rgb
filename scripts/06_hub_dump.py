"""Walk all USB hubs and fetch the HID report descriptor of 258A:002A
interface 1 via IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION."""
import ctypes
from ctypes import wintypes

setupapi = ctypes.WinDLL("setupapi")
kernel32 = ctypes.WinDLL("kernel32")

# --- proper 64-bit signatures ---
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                     wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                     wintypes.LPVOID]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wintypes.HANDLE, wintypes.LPVOID, ctypes.c_void_p,
                                                 wintypes.DWORD, wintypes.LPVOID]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.LPVOID,
                                                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                                      wintypes.LPVOID]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


GUID_HUB = GUID(0xf18a0e88, 0xc30c, 0x11d0,
                (ctypes.c_ubyte * 8)(0x88, 0x15, 0x00, 0xa0, 0xc9, 0x06, 0xbe, 0xd8))

DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x2, 0x10
GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING = 0x80000000, 0x40000000, 3
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1)

IOCTL_GET_DESCRIPTOR = (22 << 16) | (9 << 2) | 0 | 0          # CTL_CODE(FILE_DEVICE_USB=22, 9) = 0x160024
IOCTL_GET_CONNECTION_NAME = (0x22 << 16) | (13 << 2) | 0 | 0    # 0x220034


class USB_DESCRIPTOR_REQUEST(ctypes.Structure):
    _fields_ = [("ConnectionIndex", wintypes.ULONG),
                ("bmRequestType", ctypes.c_ubyte),
                ("bRequest", ctypes.c_ubyte),
                ("wValue", ctypes.c_ushort),
                ("wIndex", ctypes.c_ushort),
                ("wLength", ctypes.c_ushort)]


def hub_paths():
    hset = setupapi.SetupDiGetClassDevsW(ctypes.byref(GUID_HUB), None, None,
                                         DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if hset == INVALID_HANDLE_VALUE or hset == -1:
        err = kernel32.GetLastError()
        raise OSError(f"SetupDiGetClassDevs failed err={err}")
    paths = []
    iface = None

    class IFACE(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID),
                    ("Flags", wintypes.DWORD), ("Reserved", ctypes.c_size_t)]
    iface = IFACE()
    iface.cbSize = ctypes.sizeof(IFACE)
    idx = 0
    first_err = None
    while setupapi.SetupDiEnumDeviceInterfaces(hset, None, ctypes.byref(GUID_HUB), idx, ctypes.byref(iface)):
        idx += 1
        need = wintypes.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(hset, ctypes.byref(iface), None, 0,
                                                  ctypes.byref(need), None)

        class DETAIL(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("Pad", wintypes.DWORD),
                        ("Path", ctypes.c_wchar * 512)]
        d = DETAIL()
        d.cbSize = 8  # x64 convention: DWORD cbSize + alignment pad; DevicePath at offset 8
        ok = setupapi.SetupDiGetDeviceInterfaceDetailW(hset, ctypes.byref(iface), ctypes.byref(d),
                                                       ctypes.sizeof(d), None, None)
        if not ok:
            first_err = kernel32.GetLastError()
            continue
        paths.append(ctypes.wstring_at(ctypes.addressof(d) + 4))
    if idx == 0:
        raise OSError(f"SetupDiEnumDeviceInterfaces: no items, err={kernel32.GetLastError()}")
    if first_err:
        print("note: some detail calls failed err=", first_err)
    setupapi.SetupDiDestroyDeviceInfoList(hset)
    return paths


def ioctl(h, code, inbuf, outlen, insize=None):
    outbuf = ctypes.create_string_buffer(outlen)
    ret = wintypes.DWORD(0)
    if insize is None:
        insize = ctypes.sizeof(inbuf)
    ok = kernel32.DeviceIoControl(h, code, ctypes.byref(inbuf) if not isinstance(inbuf, (bytes, bytearray, ctypes.Array, ctypes._SimpleCData)) else inbuf,
                                  insize, outbuf, outlen,
                                  ctypes.byref(ret), None)
    return ok, ret.value, outbuf


def main():
    vid, pid = 0x258A, 0x002A
    report_desc = None
    hubs = hub_paths()
    print(f"hubs found: {len(hubs)}")
    for hp in hubs:
        print("  hub:", hp)
        h = kernel32.CreateFileW(hp, GENERIC_WRITE | GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        if h == INVALID_HANDLE_VALUE or h == -1:
            print("   open failed", kernel32.GetLastError())
            continue
        try:
            for port in range(1, 33):
                req = USB_DESCRIPTOR_REQUEST()
                req.ConnectionIndex = port
                req.bmRequestType, req.bRequest = 0x80, 6
                req.wValue, req.wIndex, req.wLength = 0x0100, 0, 18
                ok, n, outbuf = ioctl(h, IOCTL_GET_DESCRIPTOR, req, 12 + 18)
                if not ok or n < 12 + 18:
                    continue
                dev = outbuf.raw[12:12 + 18]
                if dev[8] | (dev[9] << 8) != vid or dev[10] | (dev[11] << 8) != pid:
                    continue
                print(f"Found K552 at {hp} port {port}")
                for ifc in (1, 0):
                    req = USB_DESCRIPTOR_REQUEST()
                    req.ConnectionIndex = port
                    req.bmRequestType, req.bRequest = 0x81, 6
                    req.wValue, req.wIndex, req.wLength = 0x2200, ifc, 4096
                    ok, n, outbuf = ioctl(h, IOCTL_GET_DESCRIPTOR, req, 12 + 4096)
                    print(f"  interface {ifc}: ok={ok} bytes={n - 12 if ok else 0}")
                    if ok and n > 12:
                        rd = outbuf.raw[12:n]
                        path = rf"D:\keyboard reverse\docs\report_descriptor_if{ifc}.bin"
                        open(path, "wb").write(rd)
                        print(f"  saved {len(rd)} bytes -> {path}")
                        print("  " + rd[:96].hex(" "))
                        if ifc == 1:
                            report_desc = rd
        finally:
            kernel32.CloseHandle(h)
    if report_desc is None:
        print("!! report descriptor not found")


if __name__ == "__main__":
    main()
