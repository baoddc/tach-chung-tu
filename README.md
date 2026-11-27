# Tách chứng từ PDF (Phiếu nhập kho / Phiếu xuất kho)

Công cụ tách file PDF scan chứng từ kho thành từng phiếu riêng, **đặt tên file theo Số phiếu**.

- Tự nhận trang đầu phiếu bằng ảnh mẫu tiêu đề, chỉ OCR vài dòng cần thiết, nên chạy nhanh.
- Hỗ trợ mẫu phiếu 2026 (`Số phiếu (No.): 5000043106`) và mẫu trước 2026 (`Số: NK25/01-0008`, `Số phiếu: PX25/01-0023`), kể cả trang scan nằm ngang.
- Phiếu công ty con / nội bộ: `NM26/01-0135`, `AH-PNK2026/9-0072`.
- Tự lọc chữ viết tay dính vào số phiếu. Trang không đọc được số được ghi vào `bao-cao.txt` kèm số phiếu trước/sau.
- Chạy lại thì bỏ qua file đã xong. Có thể đẩy kết quả lên Google Drive.

## Cách dùng

**Bản exe (không cần cài Python):** bấm đúp `tach.exe` rồi trả lời các câu hỏi (folder nguồn, folder đích, có tách phiếu nội bộ không, có đẩy lên Google Drive không).

**Bản Python:**
```
pip install pymupdf rapidocr-onnxruntime opencv-python numpy google-api-python-client google-auth-oauthlib
tach.bat            (hoặc: python tach_pdf.py --hoi)
```
Giữ 3 ảnh mẫu `mau_tieu_de_*.png` cạnh `tach_pdf.py`.

Kết quả: `<folder đích>\NK\<số phiếu>.pdf`, `<folder đích>\PX\<số phiếu>.pdf`, `bao-cao.txt`.

## Đẩy lên Google Drive

Cần file `credentials.json` (OAuth, loại Desktop app) đặt cạnh `tach.exe` / `tach_pdf.py`. Xem [HUONG-DAN-DRIVE.txt](HUONG-DAN-DRIVE.txt).
**Không đưa `credentials.json` và `token.json` lên GitHub** (đã có trong `.gitignore`).

## Đóng gói exe

```
python -m PyInstaller --onefile --console --name tach ^
  --add-data "mau_tieu_de_NK.png;." --add-data "mau_tieu_de_PX.png;." --add-data "mau_tieu_de_PX_cu.png;." ^
  --collect-all rapidocr_onnxruntime --collect-all pymupdf --collect-binaries onnxruntime ^
  --collect-data googleapiclient --hidden-import google_auth_oauthlib.flow --hidden-import googleapiclient.http ^
  --exclude-module matplotlib --exclude-module tkinter tach_pdf.py
```

## Giấy phép

[MIT](LICENSE) — Copyright (c) 2026 Mr.Storm and contributors
