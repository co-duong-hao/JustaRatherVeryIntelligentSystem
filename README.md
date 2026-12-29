# J.A.R.V.I.S. cho Windows

Trợ lý cá nhân dùng tiếng Anh, chạy trên máy. Giao diện, bộ lệnh Windows và phần giọng nói được viết riêng. Phần hội thoại dùng `OllamaEngine.stream` và kiểu tin nhắn của [OpenJarvis](https://github.com/open-jarvis/OpenJarvis/tree/dfb05ada8108f03825737678cd9640b4a8fdbe85), kết nối Qwen3 4B Instruct qua Ollama.

## Dùng ngay

1. Khi biểu tượng **J** ở khay hệ thống đang chờ từ gọi, nói **“Hey Jarvis, tell me about Mars.”** Nếu Jarvis chưa chạy, nhấp đúp **JARVIS.cmd** để khởi động. Mic nền hoạt động cả khi đóng [bảng điều khiển](http://127.0.0.1:8765/).
2. Hỏi tiếp bằng tiếng Anh, chẳng hạn **“How big is it?”**. Bạn có thể nói xen vào lúc Jarvis đang trả lời. Chỉ cần gọi tên một lần khi bắt đầu cuộc trò chuyện, không cần bấm nút hay chờ tiếng bíp. Dừng khoảng một giây ở cuối mỗi câu.
3. Mặc định, sau 60 giây im lặng Jarvis trở về trạng thái chờ. Nói **“Keep listening”** để bỏ giới hạn thời gian riêng cho cuộc trò chuyện này. Để lưu lựa chọn cho các lần sau, vào **Settings → Return to standby after** và chọn 30 giây, 1 phút, 2 phút, 5 phút hoặc **Never**.
4. Nói **“Go to sleep”**, **“End conversation”** hoặc **“Goodbye”** để kết thúc. Bạn cũng có thể bấm **End chat** trên trang hoặc chọn **End conversation** ở khay hệ thống. Lần gọi tiếp theo bắt đầu cuộc trò chuyện mới. Khóa màn hình, đổi mic hoặc phát hay thu âm trên bảng điều khiển cũng kết thúc phiên nền.

## Ngắt lời khi Jarvis đang nói

Với câu hỏi thông thường, hãy nói thẳng câu tiếp theo. Jarvis dừng đọc và giữ ngữ cảnh. Với **lệnh điều khiển máy tính** nói chồng lên giọng Jarvis, bạn cần nhắc lại lệnh sau khi Jarvis ngừng nói. Ví dụ, nếu bạn nói “Open Chrome” khi Jarvis đang trả lời, hãy nhắc lại “Open Chrome” khi loa đã im. Cách này giúp tránh việc Jarvis thực hiện lệnh do tiếng vọng từ loa.

Bạn cũng có thể bấm **Stop** hoặc nhấn **Esc** khi trang điều khiển đang được chọn, hay chọn **Stop speaking** trên biểu tượng J ở khay hệ thống. Dừng đọc không hoàn tác thao tác Windows đã thực hiện.

Jarvis không xác thực người nói. Tiếng người khác hoặc âm thanh phát từ loa có thể ngắt lời hoặc kích hoạt lệnh. Dùng tai nghe nếu có tiếng vọng. Tắt mic nền khi cần riêng tư hoặc khi rời máy.

## Gửi một tin nhắn trên trình duyệt

Nhấn lõi sáng, nút mic hoặc **Alt + M** để nói một câu. Cho phép trang dùng micrô khi trình duyệt hỏi. Nghỉ một giây hoặc nhấn mic lần nữa để gửi. **Esc** hủy ghi âm hoặc dừng đọc. Để gõ tin nhắn, nhấn **Enter** để gửi và **Shift + Enter** để xuống dòng. Biểu tượng lịch sử ở góc trên cho phép mở lại hoặc xóa từng cuộc trò chuyện.

Mỗi lượt nói ở chế độ nền dài tối đa khoảng 22 giây. Jarvis đọc tối đa 520 ký tự trong phiên nền và 900 ký tự trên trình duyệt. Chọn **Settings → Preview voice** để nghe thử.

## Chạy nền và khởi động cùng Windows

Bản trên máy này đã được cấu hình tự chạy khi tài khoản Windows hiện tại đăng nhập. Đóng tab vẫn giữ mic nền. Bấm mũi tên **^** ở khay hệ thống để tìm biểu tượng **J**, bấm đúp để mở bảng điều khiển hoặc bấm phải để chọn các mục sau.

- **Listen for Hey Jarvis** bật hoặc tắt mic nền. Cũng có thể nhấn công tắc trên trang hoặc gọi “Hey Jarvis” rồi nói “Turn off the microphone”. Lựa chọn được lưu qua lần mở sau. Khi mic đã tắt, cần dùng chuột để bật lại.
- **Start at sign-in** quản lý lối tắt Windows Startup của tài khoản hiện tại. Để chuyển thư mục dự án, tắt mục này trước rồi bật lại sau khi cài ở đường dẫn mới. Có thể kiểm tra bằng `.venv\Scripts\python.exe startup.py` và thêm `--enable` hoặc `--disable` để thay đổi.
- **Quit J.A.R.V.I.S.** hoặc **Stop.cmd** dừng máy chủ và mic, giữ nguyên Ollama và tùy chọn tự khởi động. Nhắc việc quá hạn trong lúc ngủ, tắt máy hoặc thoát sẽ hiện khi chương trình chạy lại.

Trợ lý dùng mic Windows mặc định khi màn hình mở khóa. Kiểm tra tên thiết bị trong Settings trên bảng điều khiển. Nếu không nghe được, kiểm tra đầu vào và quyền mic cho ứng dụng máy tính trong Windows rồi bật lại mic nền.

## Điều khiển Windows bằng mic nền

Mỗi lượt đọc một lệnh. Khi Jarvis đang nói, hãy chờ Jarvis dừng rồi nhắc lại lệnh điều khiển máy tính.

| Tác vụ | Câu lệnh |
| --- | --- |
| Ứng dụng | Open Chrome · Open Edge · Open Notepad · Open settings · Open Downloads · Open Jarvis |
| Cửa sổ | Switch windows · Minimise window · Maximise window · Snap left · Snap right · Show desktop |
| Trình duyệt | Open a new tab · Next tab · Previous tab · Go back · Refresh · Reopen closed tab |
| Âm thanh và màn hình | Set volume to forty percent · Increase volume · Mute · Unmute · Lower brightness · Take a screenshot |
| Phát nhạc | Pause music · Play music · Next track · Previous track |
| Con trỏ | Show grid · Select cell 25 · Move mouse right 20 · Move mouse to screen 2 · Hide grid |
| Tương tác | Click · Right click · Double click · Scroll down · Scroll up |
| Soạn thảo | Type hello · Select all · Copy · Paste · Save file · Undo |
| Hệ thống | Lock computer · Shut down computer · Restart computer |

Lưới có 60 ô mỗi màn hình và tự ẩn sau 45 giây. Chọn ô chỉ di chuyển con trỏ. Kiểm tra vị trí rồi nói “Click”. Phím tắt phụ thuộc ứng dụng đang chọn. Nhấp chuột có thể kích hoạt ngay nút dưới con trỏ. Các lệnh gõ, dán, cắt, xóa, Enter, đóng cửa sổ hoặc tab, khóa, tắt và khởi động lại cần xác nhận trực tiếp trên máy. Hộp thoại mặc định chọn Không.

Có thể mở thêm ứng dụng có tên khớp chính xác với một lối tắt Start Menu trỏ tới tệp thực thi. Ứng dụng chạy quyền quản trị, màn hình bảo mật và các chương trình có phím tắt riêng có thể không nhận lệnh. Không thực thi mã tùy ý.

## Thử các lệnh

| Nhập hoặc nói | Kết quả |
| --- | --- |
| Help me learn Python in a week | Trao đổi với AI trên máy |
| Take a note, buy coffee | Lưu thông tin giữa các phiên |
| Read my notes | Đọc danh sách đã lưu |
| Remind me to stretch in twenty minutes | Hẹn giờ và báo bằng hộp thoại Windows |
| Remind me to call home at 8 AM tomorrow | Đặt giờ theo đồng hồ Windows |
| Show my reminders | Liệt kê nhắc việc |
| System status | Đọc CPU, RAM, dung lượng trống và thời gian hoạt động |
| Open Notepad | Mở ứng dụng đã có trên máy |
| Weather in London | Tra địa điểm và dự báo trong ngày từ [Open-Meteo](https://open-meteo.com/) |
| Search for OpenJarvis Stanford | Trả về trích đoạn và đường dẫn web |

Có thể chọn ngày giờ bất kỳ bằng dấu **+** ở bảng Reminders. Lệnh chỉ có giờ được hiểu là lần kế tiếp đồng hồ chỉ giờ đó. Dấu kiểm ở mỗi mục xóa nhắc việc khỏi danh sách. Ghi chú có thể xóa bằng biểu tượng thùng rác.

Danh sách mở nhanh gồm Máy tính, Notepad, Explorer, VS Code (nếu đã cài), YouTube, Google, Gmail, GitHub, Spotify và Facebook. Chỉ các lệnh được nhận ra từ câu nhập trực tiếp mới thực hiện thao tác. Phản hồi do AI tạo không được chuyển thành lệnh hệ điều hành. Kiểm tra bảng nhắc việc sau khi đọc lệnh bằng giọng nói.

## Dữ liệu và kết nối

- Máy chủ chỉ lắng nghe tại `127.0.0.1:8765`. Ollama dùng `127.0.0.1:11434`. Không cần API key. Không chuyển tiếp các cổng này ra mạng.
- Sau khi tải mô hình, hội thoại, giọng nói, ghi chú, nhắc việc và đo tài nguyên hoạt động cục bộ. Tìm kiếm gửi truy vấn tới dịch vụ tìm kiếm, thời tiết gửi tên địa điểm và tọa độ thành phố tới Open-Meteo. Mở website dùng kết nối của trình duyệt.
- Lịch sử, ghi chú, nhắc việc nằm trong `data/jarvis.sqlite`, không mã hóa. Người có quyền truy cập tài khoản Windows hoặc chương trình cục bộ có thể đọc chúng. Xóa chat không xóa ghi chú. Ghi chú đã xóa có thể vẫn xuất hiện trong hội thoại cũ.
- Âm thanh chỉ được xử lý trong RAM. openWakeWord nhận từ gọi trên CPU, Whisper nhận phần lệnh sau đó. Các lệnh Windows xử lý trực tiếp trong desktop.py không lưu trong hội thoại. Những câu chuyển sang hội thoại, ghi chú, tra cứu và nhắc việc được lưu như tin nhắn. AI sử dụng tối đa 8 lượt gần đây trong cuộc trò chuyện và một phần ghi chú gần nhất. Kiểm tra lại các thông tin quan trọng.
- Đây là bản tích hợp chọn lọc, không bật tác tử shell, truy cập tài khoản email, điều khiển nhà thông minh hay tự động thực hiện giao dịch.

## Cài lại trên Windows

Cần [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/) và [Ollama](https://ollama.com/). Giữ thư mục `upstream` hoặc clone dự án kèm submodule. Chạy **Setup.cmd** để tạo môi trường Python 3.12, cài các phiên bản trong `requirements.txt`, tải giọng nói và mô hình. Tệp lớn có thể tải tiếp sau khi ngắt. Chạy lại Setup khi mạng ổn định. Cần khoảng 4–5 GB trống nếu bắt đầu từ đầu.

- [openWakeWord của David Scripka](https://github.com/dscripka/openWakeWord) dùng mô hình Hey Jarvis v0.1 và hai mô hình trích đặc trưng từ bản v0.5.1. Các mô hình huấn luyện sẵn dùng [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), dành cho mục đích phi thương mại.
- Mô hình hội thoại [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct) do Ollama quản lý. Ngữ cảnh 4096 token, tối đa 900 token trả lời.
- Nhận giọng [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) trên CPU INT8. Tổng hợp giọng [Piper en_GB-jarvis-high](https://huggingface.co/vishalrao8/piper-jarvis-high) của cộng đồng, mô phỏng giọng J.A.R.V.I.S. bằng tiếng Anh–Anh. Hai tệp trọng số được kiểm SHA-256 khi cài.
- OpenJarvis giữ giấy phép trong `upstream/LICENSE`. Biểu tượng Lucide, phông Manrope và Space Grotesk dùng các giấy phép trong `web/`. Giao diện không cần CDN hay Node khi chạy.
- Nếu giao diện không mở, xem `data/server.log` và kiểm tra cổng 8765. Nếu trạng thái báo thiếu mô hình, chạy `ollama list` và `ollama pull qwen3:4b-instruct` hoặc mở lại Setup. Lần hỏi hoặc nói đầu tiên có thể chậm do nạp mô hình.

## Kiểm thử

Chạy ở PowerShell trong thư mục này. Hai biến môi trường bật kiểm thử với mô hình thật. Bỏ qua hai dòng đầu để chạy các bài kiểm thử không cần mô hình. Dữ liệu thử nằm trong thư mục tạm, không gửi âm thanh ra ngoài, không bật micrô.

```powershell
$env:JARVIS_LIVE = '1'
$env:JARVIS_VOICE = '1'
.\.venv\Scripts\python.exe -X utf8 -m unittest -v
```
