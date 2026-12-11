# GTA6Installer — ZipStream Portable

Công cụ Windows tải và giải nén file ZIP trực tiếp từ mạng vào ổ đĩa. Không cần giữ thêm toàn bộ bản ZIP trước khi giải nén. Bản portable đã kèm Python và thư viện cần thiết.

## Tải về

Vào [Releases](https://github.com/itzBaowy/GTA6Installer/releases/latest), tải `ZipStream-Portable-1.0.0.zip`, giải nén rồi mở `ZipStream.exe`. Có thể tải riêng file EXE nếu không cần hướng dẫn và mã nguồn đi kèm.

Hỗ trợ Windows 10/11 64-bit. Không cần cài Python hoặc chạy với quyền quản trị.

## Sử dụng

1. Lấy link tải **file ZIP trực tiếp** trên chính máy sẽ tải; có thể sao chép từ IDM/FDM.
2. Dán link vào ô đầu tiên.
3. Nhập đường dẫn thư mục lưu, ví dụ `D:\Games`, hoặc bấm **Chọn thư mục…**.
4. Bấm **Kiểm tra link** để xem dung lượng, rồi **Bắt đầu / Tiếp tục**.

Cửa sổ hiển thị tổng tiến độ, tiến độ file hiện tại, tốc độ trong khoảng 15 giây gần nhất, tốc độ trung bình và thời gian ước tính. Tốc độ hiển thị tính theo dữ liệu giải nén đã ghi; có thể khác tốc độ byte nén trên mạng.

Chọn **Dừng và giữ file** để dừng. Khi tiếp tục, dùng cùng thư mục đích. Link hết hạn có thể được thay bằng link mới tới **cùng bản ZIP**.

## Tiếp tục file dở hoạt động thế nào?

- Nếu mạng bị ngắt khi ứng dụng vẫn chạy, ứng dụng tự kết nối lại tại đúng byte nén và giữ bộ giải nén đang chạy.
- Nếu đóng rồi mở lại ứng dụng, dữ liệu dở được giữ trong file `.remotezip-part`. Ứng dụng phải đọc lại phần đầu từ mạng và đối chiếu để khôi phục luồng giải nén; việc tiếp tục không bỏ qua hoàn toàn dữ liệu mạng trước đó. % tổng có thể đứng yên trong bước này.
- File hoàn tất được kiểm tra kích thước và CRC. File có sẵn nhưng khác nội dung không bị ghi đè.
- Chỉ một tác vụ được ghi vào cùng thư mục tại một thời điểm.

## Định dạng và dung lượng

- ZIP/ZIP64 không mã hóa: Store, Deflate và Zstandard.
- Máy chủ HTTP/HTTPS phải hỗ trợ Range và trả đúng HTTP 206.
- RAR, 7z, ZIP có mật khẩu, link trang HTML và các kiểu nén ZIP khác chưa được hỗ trợ.
- Cần đủ dung lượng cho dữ liệu giải nén còn thiếu và ít nhất 5 GiB dự phòng. Cập nhật và dữ liệu game có thể cần thêm chỗ.
- Link trực tiếp có thể hết hạn hoặc bị ràng buộc với IP. Mỗi người cần tự lấy link trên máy của mình.

Ứng dụng không kèm game, không nhúng link tải cá nhân, không lưu thông tin đăng nhập và không tự chạy các file tải về.

Xem [hướng dẫn chi tiết](HUONG-DAN.txt) và giấy phép thư viện trong [LICENSES](LICENSES).

## Build từ mã nguồn

Yêu cầu Windows x64 và Python 3.12. Chạy `build.cmd`; kết quả ở `dist/ZipStream.exe`.

```powershell
python -m venv .build-env
.build-env\Scripts\python.exe -m pip install -r requirements.txt
.build-env\Scripts\python.exe -m PyInstaller --onefile --windowed --noupx --name ZipStream --collect-all zstandard src/zipstream.py
```

## Kiểm tra

```powershell
.build-env\Scripts\python.exe src/zipstream.py --self-test --report self-test.json
dist\ZipStream.exe --self-test --report exe-test.json
dist\ZipStream.exe --ui-smoke --report ui-test.json
```

13 kiểm tra bao gồm giải nén/CRC của ba kiểu ZIP, nhiều frame Zstandard, ngắt mạng, tiếp tục file dở, giữ file có sẵn, kiểm tra đường dẫn, link hết hạn, ổ thiếu chỗ và khóa tác vụ cùng thư mục. Bản EXE cũng được chạy các kiểm tra này trước khi phát hành.
