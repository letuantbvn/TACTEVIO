<div align="center">

<img src="assets/app.png" width="104" alt="TACTEVIO logo">

# TACTEVIO

**Control Beyond the Screen.**

Turn an Android phone into a customizable Windows control deck and desk display.

Control Deck • Live Dashboard • USB / LAN • Local Automation

![Version](https://img.shields.io/badge/version-4.0.2-f1a85d)
![Windows](https://img.shields.io/badge/Windows-PC-0078D4)
![Android](https://img.shields.io/badge/Android-6%2B-3DDC84)
![Local](https://img.shields.io/badge/architecture-local--first-73d8b6)

[Giới thiệu](#giới-thiệu) · [Tải phần mềm](#tải-phần-mềm) · [Tính năng](#tính-năng) · [Cài đặt](#cài-đặt-và-kết-nối) · [Build](#phát-triển-và-build) · [Lịch sử](#lịch-sử-phiên-bản)

</div>

## Giới thiệu

TACTEVIO biến điện thoại Android thành bộ điều khiển Windows có thể tùy biến cho công việc thiết kế, lập trình, Office, streaming và giải trí. PC Companion cung cấp Deck Studio để tạo nút, trang, workflow và dashboard; Android hiển thị giao diện và gửi thao tác đến PC đã ghép nối. Không cần mua thiết bị macro chuyên dụng, không cần cloud hay tài khoản online để sử dụng chức năng cốt lõi.

**V4.0.2 — TACTEVIO Rebranding** giữ toàn bộ chức năng V4.0.1, đổi tên và biểu tượng PC/Android/Setup. V4.0.1 tập trung vào ổn định kết nối, giảm xử lý lặp khi đồng bộ deck, duy trì ngữ cảnh giao diện và bộ cài gọn gàng. Không phải sản phẩm của Elgato hay PhoneBox.

## Tải phần mềm

Repository dự kiến: [TACTEVIO](https://github.com/letuantbvn/TACTEVIO), trang tải bản phát hành: [GitHub Releases](https://github.com/letuantbvn/TACTEVIO/releases). Các liên kết này chỉ hoạt động sau khi repository và release được công bố.

> Bản V4.0.2 được build và kiểm tra nội bộ. Các tên file sau là tài sản cần upload lên GitHub Release tag v4.0.2; nếu chưa xuất hiện trên trang Releases, sử dụng file trong thư mục dist của máy build. Không có cơ chế tải/cài tự động qua Internet.

| File | Dùng cho |
|---|---|
| TACTEVIO_Setup_v4.0.2.exe | Khuyến nghị: bộ cài Windows, kèm APK, README và extension |
| TACTEVIO_PC_v4.0.2.exe | PC Companion portable |
| TACTEVIO_v4.0.2.apk | Android, package vn.streamdesk.remote, versionCode 33 |
| release_v402.json và release_v402.sig | Manifest và chữ ký RSA-SHA256 cho Update Center |
| SHA256SUMS.txt | Kiểm tra SHA-256 của các file release |

Cài Setup nếu sử dụng lần đầu. APK đi kèm trong thư mục Android của bản cài. Tải bản portable cùng APK riêng nếu không muốn dùng Setup. Cần giữ các file manifest, signature, EXE và APK đúng tên trong cùng thư mục nếu dùng Update Center. Không tải bộ cài từ nguồn không tin cậy.

Windows: Get-FileHash -Algorithm SHA256 .\TACTEVIO_Setup_v4.0.2.exe. So sánh với SHA256SUMS.txt. Manifest xác minh EXE/APK, không phải chữ ký Authenticode của Setup; APK được ký bằng khóa hiện có, không phải bản phát hành Play Store.

## Tính năng

### Control Deck & Deck Studio
- Workspace, page, folder, theme riêng; quản lý, sắp xếp, import/export, starter packs; tối đa 30 workspace và 80 widget/page.
- Button, slider, dial/knob, touchpad, folder, audio, monitor, integration và dynamic widget. Icon Basil, ảnh riêng, màu sắc và bố cục tùy biến.
- Action Library, kéo thả, Inspector, undo/redo, draft tự lưu và lịch sử. Ctrl+S lưu draft; Publish mới cập nhật điện thoại.
- Điều khiển phím tắt, mở ứng dụng, URL, media, âm lượng, chuột và bàn phím; guarded hotkey kiểm tra đúng foreground trước khi gửi. Tùy chọn Wake-on-LAN phụ thuộc cấu hình mạng/BIOS.
- Visual Workflow: sequence, IF/ELSE, Repeat, canvas, templates, debugger mô phỏng và export trace. Giới hạn 12 node mỗi sequence, độ sâu 3, tối đa 60 bước thực thi. Dry run không gửi lệnh thật.

### Professional Dashboard & Display Studio Pro
- CPU, GPU, RAM, disk, network RX/TX, GPU temperature khi phần cứng hỗ trợ; clock, media Windows GSMTC, weather tùy chọn Open-Meteo, phone health.
- Dynamic Widget: metric, progress, gauge, sparkline, status, clock và dynamic text.
- Designer bố cục tự do, kéo thả, resize, font, màu, opacity; tối đa 8 trang và 16 widget mỗi hướng, profile theo điện thoại.
- Landscape / Portrait độc lập, Auto theo cảm biến; Smart Stack 2–6 widget, chuyển thủ công hoặc 10–60 giây; Live Preview dùng telemetry thực trên PC (không stream màn hình Android).
- Smart Display Lock: mặc định khóa sau 30 giây, giữ để mở khóa 2 giây, Clean Display và Remember Display. Không thay thế khóa hệ thống.
- OLED dim/pixel shift, Power Standby khi offline; Battery Care tùy chọn báo mức pin/nhiệt độ và nhắc sạc, không tự cắt điện USB.

### Daily Productivity
- Focus Timer 25/5/15 phút, countdown tùy chỉnh, stopwatch, pause/resume/reset.
- Checklist (40 mục), Quick Note (4.000 ký tự), lưu local trên Android, dùng được offline.
- Quick Share hai chiều (2.000 ký tự, giữ tạm 5 phút trên PC): nhập/dán, gửi, nhận và copy thủ công; không đọc clipboard nền.
- Smart App Dock: tối đa 40 cửa sổ desktop, tên executable, CPU/RAM theo mẫu, focus/minimize/maximize. Không đọc title tài liệu hoặc kill process. Cần PC bật quyền riêng theo thiết bị.

### Intelligent Control Deck
- Event Rule Engine: CPU/GPU/RAM/disk, disk free, nhiệt GPU, foreground executable, PC idle, OBS recording đã cấp quyền.
- Tối đa 32 rule; hold 0–600s, cooldown 10–3.600s, priority 0–100. Actions: Notify, Workspace, Display, Dim. Không tự chạy macro/hotkey/shell.
- Rule Studio trên PC, Notification Center trên cả PC và Android (tối đa 80 sự kiện trong RAM). Android có số chưa đọc và cảnh báo offline; không có push nền.
- Context Automation đợi tối thiểu 15s không tương tác, tránh chuyển lặp, tôn trọng Smart Display Lock. Rules mặc định tắt; cần Save và Start rules mỗi phiên Companion.

### Kết nối và tích hợp ứng dụng
- LAN discovery UDP/mDNS, QR pairing có xác nhận PC, TLS certificate pinning, phiên xác thực, phân quyền và chống replay.
- USB qua ADB reverse, khôi phục thiết bị đã chọn, chuyển USB/LAN cùng PC đã xác minh, cài APK có xác minh manifest. Không bật ADB qua Wi-Fi.
- Multi-PC Operations Center, Fleet dashboard/health, Connection Center, revoke quyền. Không chạy nhiều bản Companion cùng identity.
- Application packs: Office, Adobe, Figma, Blender, VS Code, OBS và ETS2. Native COM/OBS WebSocket/local bridge/guarded shortcut tùy ứng dụng và quyền.
- Local Plugin Marketplace (SDK V1): review/enable, thêm tile vào draft và Publish. Không tự cài extension bên ngoài. Không dùng plugin không tin cậy.

## Cách hoạt động

```mermaid
flowchart LR
  A[Android Control Deck / Display] <-->|TLS WebSocket + HTTPS| B[Windows Companion]
  B --> C[Deck Studio / Workspace / Workflow]
  B --> D[Telemetry / Audio / Integration]
  B --> E[Event Rules / Notifications]
  C --> F[(Local configuration)]
  D --> G[Windows apps / hardware]
  H[USB cable + ADB reverse] -. alternative transport .-> B
```

1. PC chạy Companion và cấp QR chứa thông tin endpoint/pin ghép nối.
2. Android ghép nối với PC được chọn, xác minh chứng chỉ và nhận token theo quyền cấp.
3. Kết nối HTTPS/WebSocket qua LAN (mặc định PC port 8765, discovery UDP 8767) hoặc USB (Android loopback 18765 → PC).
4. PC gửi deck công khai và telemetry; revision đổi khi Publish. V4.0.1 cache layout đã kiểm tra, không đọc/validate/hash lại nếu file không đổi. Command có phiên, quyền, request ID, thời hạn; không tự gửi lại sau timeout.
5. PC chạy action đã được cấu hình; Android hiển thị kết quả/trạng thái. Với rule tự động, chỉ đổi giao diện hoặc thông báo. Lệnh gửi thành công không đảm bảo ứng dụng đích đã thực hiện đúng.

## Cài đặt và kết nối

**Yêu cầu:** PC Windows 10/11 x64 (build/QA trên Windows 11), Android 6.0 trở lên (min API 23, target 35). Wi-Fi/LAN tin cậy hoặc cáp USB truyền dữ liệu. GPU, OBS, bridge và media phụ thuộc thiết bị/phần mềm tương ứng. Chưa nghiệm thu mọi bản Windows/Android.

### 1. Windows
1. Chạy TACTEVIO_Setup_v4.0.2.exe, chọn thư mục (mặc định %LOCALAPPDATA%\TACTEVIO; tự chọn thư mục StreamDeskPro nếu có dữ liệu bản cũ), shortcut nếu cần.
2. Mở TACTEVIO, nhấn Start để bật Companion. Setup không tự mở server hay firewall.
3. Cài nâng cấp cùng thư mục để giữ deck/draft/pairing/rules. Đóng hẳn Companion cũ kể cả tray trước khi cập nhật. Migration chỉ vào thư mục dữ liệu trống; sao lưu trước khi chuyển máy.
4. APK ở Android/, tài liệu ở Documentation/README.md. Extension tùy chọn ở dist/extensions/. Gỡ qua Windows Installed apps; giữ dữ liệu người dùng.

### 2. Android qua LAN
1. Cài APK, cho phép cài từ nguồn tương ứng nếu Android hỏi; cập nhật trực tiếp nếu cùng chữ ký.
2. Cùng mạng tin cậy với PC. Trên PC chọn Pair / QR, trên điện thoại chọn Devices và quét QR hoặc nhập link; duyệt ghép nối trên PC.
3. Cấp quyền tối thiểu cần dùng. Đợi CONNECTED; chọn workspace hoặc Display. Không mở port ra WAN.

### 3. Android qua USB
1. Tải [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) chính thức, giải nén; dùng cáp dữ liệu, bật USB debugging trên điện thoại của bạn và xác nhận RSA của PC tin cậy.
2. Trên PC Start Companion → Operations → USB Connection → Locate adb.exe → Enable USB.
3. Cắm một điện thoại vật lý đã cấp quyền, dùng Pair USB lần đầu hoặc chọn PC đã ghép nối. Auto restore/auto launch chỉ hoạt động nếu chủ động bật.
4. Install / update signed APK cài bản đi kèm đã xác minh, giữ dữ liệu app; không tự gỡ app hoặc downgrade. Android có thể yêu cầu mở khóa và xác nhận. Tắt debugging khi không cần.

### 4. Thiết kế deck và display
- Tạo workspace → Add Widget hoặc kéo từ Action Library → cấu hình action/appearance → Save draft → Publish. Thử từng action trên ứng dụng đang mở trước khi đưa vào workflow.
- Operations → Display Studio Pro → chọn trang/template → Landscape hoặc Portrait → thêm widget/Smart Stack → bật Real Live Preview → Save. Android Display sẽ nhận layout.
- Tools → Daily Productivity để dùng công cụ local; Quick Share/App Dock cần cấp quyền tại Operations → Daily Productivity.
- Operations → Intelligent Control Deck / Rule Studio → chọn trigger, điều kiện, hold/cooldown, action và target → Enabled → Save → Start rules. Android Alerts hoặc Tools → Notification Center. Có thể tắt auto context trên Android hoặc Stop rules trên PC.

## Tương thích khi đổi tên

TACTEVIO là tên mới của Stream Desk Pro. Bản 4.0.2 giữ nguyên Android package, chữ ký, QR scheme, discovery, plugin IDs, QSettings và thư mục dữ liệu cũ khi nâng cấp để không mất dữ liệu. Setup đổi tên executable và nhãn Windows, di chuyển shortcut cũ khi xác minh được. Cài đè cùng thư mục và đóng Companion trước khi cập nhật. GitHub và tên miền chưa đăng ký/đổi tên trong đợt này.

## Bảo mật và dữ liệu

Kiến trúc local-first: token hash trên PC, chứng chỉ pin trên Android, DPAPI/Keystore và quyền theo thiết bị; TLS không phải kiểm toán bảo mật độc lập. Không dùng WAN/port forwarding. Cần giữ bí mật file *.key, *.jks, *.dpapi, token, deck/draft và dữ liệu cá nhân. Weather gửi tọa độ do người dùng cấu hình đến Open-Meteo khi bật. Integration có thể giao tiếp với ứng dụng/dịch vụ do người dùng cấu hình. Quick Share không lưu lịch sử PC; Note/Checklist giữ local trên Android. Không có cơ chế đồng bộ cloud.

Không commit thư mục build, dist, .sdk, thông tin ghép nối, private key, rule cá nhân, lịch sử hoặc dữ liệu runtime. .gitignore đã cấu hình các mục này; kiểm tra git status và nội dung staged trước khi push. Không công khai bản ký nếu chưa xác minh quyền phân phối các thành phần phụ thuộc.

## Phát triển và build

| Thành phần | Công nghệ / vị trí |
|---|---|
| PC Companion | Python, PySide6; studio_qt.py, studio_model.py, studio_ux.py |
| Server và kết nối | pro_server.py, smart_connection.py, control_services.py, usb_connection.py |
| Workspace / workflow | workspace_model.py, visual_workflow.py, workflow_canvas.py, workflow_tools.py, workflow_engine.py |
| Display và telemetry | advanced_display*.py, desk_display*.py, display_preview.py, dashboard_metrics.py |
| Intelligent / Productivity | intelligent_rules.py, intelligent_ui.py, productivity*.py |
| Integrations / Fleet | integration_registry.py, integrations.py, local_bridge.py, office_native.py, obs_*.py, fleet_*.py, bridges/ |
| Android | Java native: MainActivity.java, Net.java, DeviceVault.java, DeskDisplay.java, SmartDesk.java, IntelligentDeck.java, Productivity.java |
| Resources | assets/, android_assets/, android_res/, libs/ |
| Build / Setup | build_apk.py, Build_PC.bat, Build_Release.bat, build_installer.py, Installer.cs, Install_PC.ps1 |
| Tests | tests/ — Python regression, Java state tests, installer QA |

Windows development: Python phù hợp requirements.txt (máy build Python 3.14), JDK có javac/java, Android SDK API 35 và Build Tools 35.0.0, ZXing core jar, font/icon resources. .NET Framework csc.exe tạo Setup. Cài Python dependencies: python -m pip install -r requirements.txt. setup_sdk.py tải SDK; prepare_ui_assets.py tạo assets từ nguồn Basil/Inter (cần PyQt6, fonttools, Pillow và Inter-variable.ttf); libs/zxing-core.jar, android_assets/fonts, android_assets/icons và android_res/font cần được chuẩn bị đúng cấu trúc. Các file phát sinh/SDK không commit; clone mới chưa tự chứa toàn bộ assets/build dependencies. pc_server.py còn dùng làm dependency, không chạy server HTTP legacy.

generate_brand_assets.py tạo SVG/PNG/ICO và icon Android mới từ cùng thiết kế. Build_APK.bat tạo APK; Build_PC.bat tạo EXE; Build_Release.bat build cả hai, ký manifest và tạo Setup. Release build cần debug.jks hiện hữu và khóa ký DPAPI trên host/account được ủy quyền; không tạo lại khóa ký của bản đang dùng và không chia sẻ khóa. Không có khóa private thì không thể phát hành bản cập nhật tương thích chính thức. Cần các extension trong dist/extensions/ (package_v26_bridges.py và công cụ build tương ứng).

```powershell
python -m pip check
python -m unittest discover -s tests -p "test_*.py"
javac -encoding UTF-8 -d build/v402_tests ContextState.java ProductivityTimer.java StackState.java SmartDeskState.java DisplayLockState.java tests/ContextStateTest.java tests/ProductivityTimerTest.java tests/StackStateTest.java tests/SmartDeskStateTest.java tests/DisplayLockStateTest.java
java -cp build/v402_tests vn.streamdesk.remote.ContextStateTest
# Chạy tương tự 4 lớp test còn lại.
.\Build_Release.bat
```

## Lịch sử phiên bản

| Version | Thay đổi chính |
|---|---|
| V1–V2.x | Control Deck nền tảng, LAN remote, macro, integration, fleet, plugin marketplace |
| V3.0 | Production packaging, secure sessions và quản lý release |
| V3.1–V3.2 | Deck Studio Professional UX, Workspace / Page / Folder |
| V3.3–V3.4 | Dynamic Widget Engine, Advanced Dial & Touch |
| V3.5 | Visual Workflow, Debugger và Templates; Desk Display ban đầu |
| V3.6–V3.7 | Desk Display Pro, media metadata, Advanced Display Studio |
| V3.8–V3.8.1 | Smart Display Lock, sửa bố cục Android, USB |
| V3.9 | Smart Desk Experience: fallback USB/LAN, Battery Care, Standby |
| V3.9.1 | Smart Stack, Dual Orientation, Real Live Preview |
| V3.9.2 | Daily Productivity |
| V4.0 | Intelligent Control Deck: Event Rules, Notification Center, Context Automation |
| V4.0.1 | **Stability & Performance:** cache validated deck/revision, giữ workspace/page khi reconnect, giảm dựng lại notification, Alerts trên toolbar, sửa strip ẩn, kiểm tra server ID, tạm dừng Display khi app background, migration rules, cleanup release |
| **V4.0.2** | **TACTEVIO Rebranding:** tên, icon, bộ cài và README; giữ nguyên định danh kỹ thuật để tương thích nâng cấp. |

## Kiểm thử và xử lý lỗi

Bản 4.0.2 có regression Python và Java, kiểm thử HTTPS/WSS thật trên Windows với chứng chỉ/test token tạm, test Publish và cache invalidation, build APK/EXE/Setup. Không có thiết bị Android USB được phát hiện tại thời điểm QA; chưa nghiệm thu UI/touch/cáp, OBS thực hoặc toàn bộ phần cứng điện thoại. Không coi test logic là nghiệm thu vật lý. Timer chưa có báo thức chính xác chạy nền; App Dock focus có thể bị Windows từ chối; GPU/temp/media có thể unavailable.

| Triệu chứng | Kiểm tra |
|---|---|
| VERIFYING / TLS pin | Kiểm tra đúng PC, giờ hệ thống, chứng chỉ và USB/LAN; không tắt xác minh TLS |
| Không thấy thiết bị USB | Cáp dữ liệu, Platform-Tools, driver OEM, USB debugging, RSA, adb devices |
| Deck không đồng bộ | Publish trên PC, quyền Deck, reconnect đúng PC |
| Nút app không hoạt động | Đúng ứng dụng foreground, hotkey, ACL, elevation, extension đã bật |
| Không có dữ liệu media/GPU | Kiểm tra media session, driver và quyền; không tạo số liệu giả |
| Setup bị Windows chặn | Kiểm tra hash và nguồn, hỏi quản trị viên; không bypass chính sách |

Báo lỗi tại [Issues](https://github.com/letuantbvn/TACTEVIO/issues) kèm phiên bản, Windows/Android, loại kết nối, bước tái hiện và ảnh đã loại thông tin riêng tư. Không gửi token, certificate private key hay dữ liệu ghép nối.

## Credits & licenses

Basil icons by Craftwork (CC BY 4.0) — [license](https://creativecommons.org/licenses/by/4.0/), Inter font by The Inter Project Authors (SIL OFL 1.1). Xem [NOTICE](assets/NOTICE.txt) và [Inter OFL](assets/Inter-OFL.txt). Các thư viện/extension có giấy phép riêng. Project tham khảo ý tưởng Stream Deck và [PhoneBox](https://github.com/ersinkoc/phonebox); không tuyên bố liên kết hoặc chứng nhận từ các dự án này. Chưa có giấy phép mã nguồn project được xác nhận; không mặc định MIT hay quyền sử dụng/phân phối thương mại.

---

**TACTEVIO — Control Beyond the Screen.**
