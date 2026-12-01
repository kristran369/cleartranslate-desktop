# ClearTranslate Desktop

[Read the English guide](README.md)

Dịch văn bản bôi đen, nội dung đã sao chép hoặc văn bản bạn nhập trên Linux. Đã thử trên Linux Mint 22.3 với Xfce và X11.

## Cài đặt hoặc nâng cấp

1. Tải tệp `cleartranslate-desktop_1.3.0_all.deb` từ [bản phát hành 1.3.0](https://github.com/kristran369/cleartranslate-desktop/releases/tag/v1.3.0).
2. Mở Terminal trong thư mục tải về và chạy lệnh sau.

   ```sh
   sudo apt install ./cleartranslate-desktop_1.3.0_all.deb
   ```

3. Mở **ClearTranslate Desktop** từ menu ứng dụng hoặc chạy `cleartranslate`. Lần cài mới dùng Google Translate, tự nhận diện ngôn ngữ nguồn và dịch sang tiếng Việt. Khi nâng cấp, ứng dụng giữ lựa chọn đã lưu.

Gói `.deb` chứa ứng dụng và công cụ thiết lập. Bạn có thể dùng Google Translate ngay khi có mạng. Các mô hình LibreTranslate được tải riêng nếu bạn muốn dịch ngoại tuyến.

## Thiết lập LibreTranslate để dịch khi mất mạng

Thiết lập một lần khi có Internet. Dùng tài khoản đăng nhập desktop thường, có dịch vụ systemd dành cho người dùng.

1. Nếu máy chưa có `uv`, cài theo [hướng dẫn của uv](https://docs.astral.sh/uv/getting-started/installation/). Trên Linux có `curl`, bạn có thể dùng lệnh sau.

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Chọn một trong hai lệnh tải mô hình.

   | Nhu cầu | Lệnh |
   | --- | --- |
   | Các ngôn ngữ phổ biến, gồm Anh, Việt, Tây Ban Nha, Pháp, Đức, Trung giản thể và phồn thể, Nhật, Hàn, Thái, Ý, Bồ Đào Nha và Indonesia | `cleartranslate-offline-setup` |
   | Tất cả mô hình có sẵn. Bản đã thử có 50 ngôn ngữ, chiếm khoảng 9,7 GiB cho riêng mô hình | `cleartranslate-offline-setup --all` |

   Chạy lệnh **không dùng sudo**. Bạn có thể tải nhóm phổ biến trước rồi chạy `--all` khi cần. Công cụ giữ mô hình đã cài và chỉ tải phần còn thiếu. Hãy chừa thêm dung lượng cho môi trường Python, bộ nhớ đệm và tệp tải tạm.

3. Mở ClearTranslate. Chọn **LibreTranslate (ngoại tuyến)** trong ô **Bộ dịch**. Chọn **Ngôn ngữ nguồn** hoặc **Tự nhận diện**, rồi chọn ngôn ngữ ở ô **Dịch sang**. Sau khi tải thêm mô hình, đóng và mở lại ứng dụng để thấy danh sách mới.

Dịch vụ LibreTranslate chạy trên máy và tự khởi động khi bạn đăng nhập. Một số cặp dịch đi qua ngôn ngữ trung gian như tiếng Anh nên cách diễn đạt có thể khác bản dịch trực tiếp.

### Thử dịch ngoại tuyến

Sau khi thiết lập xong, bạn có thể ngắt Internet rồi chạy lệnh sau.

```sh
cleartranslate --engine libre --source es --target vi --plain --text 'Buenos días. ¿Cómo estás?'
```

Các tùy chọn trong lệnh chỉ áp dụng cho lần chạy đó. Cửa sổ ClearTranslate nhớ bộ dịch gần nhất và lưu ngôn ngữ riêng cho từng bộ.

### Xử lý khi LibreTranslate chưa hoạt động

Kiểm tra dịch vụ và xem nhật ký bằng tài khoản desktop.

```sh
systemctl --user status cleartranslate-offline.service
journalctl --user -u cleartranslate-offline.service -n 30 --no-pager
```

- Để khởi động lại dịch vụ, chạy `systemctl --user restart cleartranslate-offline.service`.
- Nếu còn thiếu ngôn ngữ, kiểm tra xem quá trình tải mô hình đã hoàn tất rồi mở lại ứng dụng. Nếu tải bị gián đoạn, kết nối mạng và chạy lại lệnh thiết lập đã dùng.
- Nếu báo thiếu `uv`, hoàn tất bước cài `uv` rồi mở Terminal mới.
- Để dừng dịch vụ và tắt tự khởi động, chạy `systemctl --user disable --now cleartranslate-offline.service`. Các mô hình vẫn nằm trong `~/.local/share/cleartranslate-linux/libretranslate/`.

## Phím tắt trên Xfce

Chạy lệnh sau bằng tài khoản desktop để bật phím tắt.

```sh
cleartranslate-shortcuts enable
```

| Phím tắt | Tác dụng |
| --- | --- |
| **Ctrl + Alt + Y** | Dịch phần văn bản đang bôi đen trên X11 |
| **Ctrl + Alt + Shift + Y** | Dịch văn bản đã sao chép |

Cả hai phím tắt dùng bộ dịch và ngôn ngữ đã lưu. Chạy `cleartranslate-shortcuts remove` để gỡ các phím tắt do gói cài đặt tạo.

## Quyền riêng tư

Khi chọn Google Translate, văn bản cần dịch được gửi đến Google. Khi chọn LibreTranslate, văn bản được gửi đến dịch vụ nội bộ tại `127.0.0.1:17652`. Nếu dịch vụ nội bộ không chạy, ứng dụng báo lỗi và giữ nguyên bộ dịch bạn chọn.

## Tự đóng gói từ mã nguồn

Chạy `./build-deb.sh` ở thư mục gốc của repo để tạo `dist/cleartranslate-desktop_1.3.0_all.deb`. Để mở giao diện từ mã nguồn, cài `python3-gi` và `gir1.2-gtk-3.0`, rồi chạy `/usr/bin/python3 src/cleartranslate.py`. Để thiết lập ngoại tuyến từ mã nguồn, chạy `sh src/cleartranslate-offline-setup.sh` và thêm `--all` nếu cần.

## Chạy kiểm thử

Chạy lệnh sau ở thư mục gốc của repo. Bộ kiểm thử chỉ dùng thư viện chuẩn của Python, không cần mạng, GTK hay dịch vụ LibreTranslate.

```sh
python3 -m unittest discover -s tests -v
```

## Giấy phép

ClearTranslate Desktop phát hành theo [giấy phép MIT](LICENSE).
