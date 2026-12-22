"""Imagem de uma janela pelo PrintWindow (mesmo atrás de outras; não pega a tela do usuário)."""
import ctypes, win32gui, win32ui
from PIL import Image
def foto(hwnd, arq=None):
    l, t, r, b = win32gui.GetWindowRect(hwnd); w, h = r - l, b - t
    hdc = win32gui.GetWindowDC(hwnd); mdc = win32ui.CreateDCFromHandle(hdc); sdc = mdc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(mdc, w, h); sdc.SelectObject(bmp)
    ctypes.windll.user32.PrintWindow(hwnd, sdc.GetSafeHdc(), 2)
    info = bmp.GetInfo(); data = bmp.GetBitmapBits(True)
    im = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), data, "raw", "BGRX", 0, 1)
    win32gui.DeleteObject(bmp.GetHandle()); sdc.DeleteDC(); mdc.DeleteDC(); win32gui.ReleaseDC(hwnd, hdc)
    if arq: im.save(arq)
    return im
