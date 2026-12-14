#include "flutter_window.h"

#include <flutter/method_channel.h>
#include <flutter/standard_method_codec.h>

#include <algorithm>
#include <cmath>
#include <optional>

#include "flutter/generated_plugin_registrant.h"

// Owned Win32 popup: one surface, no second Flutter engine or focus transfer.
class PlayerTooltip {
 public:
  PlayerTooltip(HWND owner, flutter::BinaryMessenger* messenger)
      : owner_(owner),
        channel_(messenger, "a2_pigeon_radar/player_tooltip",
                 &flutter::StandardMethodCodec::GetInstance()) {
    channel_.SetMethodCallHandler([this](const auto& call, auto result) {
      const auto* args = call.arguments();
      if (call.method_name() == "hide") {
        if (args && std::get_if<int32_t>(args) && args->LongValue() == id_) {
          Hide();
        }
        result->Success();
      } else if (call.method_name() == "show") {
        const auto* map = args ? std::get_if<flutter::EncodableMap>(args) : nullptr;
        const bool ok = map && Show(*map);
        if (!ok) Hide();
        result->Success(flutter::EncodableValue(ok));
      } else {
        result->NotImplemented();
      }
    });
  }

  ~PlayerTooltip() {
    channel_.SetMethodCallHandler(nullptr);
    if (IsWindow(popup_)) DestroyWindow(popup_);
    if (font_) DeleteObject(font_);
  }

  void Hide() {
    if (id_) {
      ShowWindow(popup_, SW_HIDE);
      id_ = 0;
      text_.clear();
    }
  }

 private:
  template <typename T>
  static const T* Field(const flutter::EncodableMap& args, const char* key) {
    auto it = args.find(flutter::EncodableValue(key));
    return it == args.end() ? nullptr : std::get_if<T>(&it->second);
  }

  bool Show(const flutter::EncodableMap& args) {
    const auto* id = Field<int32_t>(args, "id");
    const auto* text = Field<std::string>(args, "text");
    const auto* center = Field<double>(args, "centerY");
    if (!id || !text || text->empty() || !center || !std::isfinite(*center) ||
        !IsWindowVisible(owner_) || IsIconic(owner_)) {
      return false;
    }
    const int length = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                                           text->c_str(), -1, nullptr, 0);
    if (length <= 1) return false;
    text_.resize(length);
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text->c_str(), -1,
                        text_.data(), length);
    text_.pop_back();

    RECT frame;
    POINT row{0, static_cast<LONG>(std::lround(*center))};
    MONITORINFO monitor{};
    monitor.cbSize = sizeof(monitor);
    if (!GetWindowRect(owner_, &frame) || !ClientToScreen(owner_, &row) ||
        !GetMonitorInfoW(MonitorFromWindow(owner_, MONITOR_DEFAULTTONEAREST),
                         &monitor)) {
      return false;
    }
    const RECT& work = monitor.rcWork;
    const UINT dpi = GetDpiForWindow(owner_);
    const auto px = [dpi](int n) { return MulDiv(n, dpi, 96); };
    if (!font_ || dpi != dpi_) {
      if (font_) DeleteObject(font_);
      dpi_ = dpi;
      font_ = CreateFontW(-px(13), 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                          DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                          CLEARTYPE_QUALITY, DEFAULT_PITCH, L"Segoe UI");
      if (!font_) return false;
    }
    padding_ = px(10);
    const int gap = px(6);
    const int left = frame.left - gap - work.left;
    const int right = work.right - frame.right - gap;
    const int available = std::max(left, right);
    if (available < px(140)) return false;
    RECT bounds{0, 0, std::min(px(340), available) - 2 * padding_, 0};
    HDC dc = GetDC(owner_);
    if (!dc) return false;
    HGDIOBJ old = SelectObject(dc, font_);
    const int h = DrawTextW(dc, text_.c_str(), -1, &bounds, kFlags | DT_CALCRECT);
    SelectObject(dc, old);
    ReleaseDC(owner_, dc);
    const int width = bounds.right + 2 * padding_;
    const int height = h + 2 * padding_;
    if (!h || width > available || height > work.bottom - work.top) return false;
    const int x = width <= left ? frame.left - gap - width : frame.right + gap;
    const int y = std::clamp(row.y - height / 2, work.top, work.bottom - height);

    if (!popup_) {
      WNDCLASSW cls{};
      cls.hInstance = GetModuleHandleW(nullptr);
      cls.lpfnWndProc = WindowProc;
      cls.lpszClassName = L"A2PlayerTooltip";
      if (!RegisterClassW(&cls) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
        return false;
      }
      popup_ = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
                               cls.lpszClassName, nullptr, WS_POPUP, x, y, width, height,
                               owner_, nullptr, cls.hInstance, this);
      if (!popup_) return false;
    }
    id_ = *id;
    if (!SetWindowPos(popup_, HWND_TOPMOST, x, y, width, height,
                      SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_SHOWWINDOW)) {
      return false;
    }
    InvalidateRect(popup_, nullptr, FALSE);
    return true;
  }

  static LRESULT CALLBACK WindowProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_NCCREATE) {
      const auto* create = reinterpret_cast<CREATESTRUCTW*>(lp);
      SetWindowLongPtrW(hwnd, GWLP_USERDATA,
                        reinterpret_cast<LONG_PTR>(create->lpCreateParams));
    }
    if (msg == WM_NCHITTEST) return HTTRANSPARENT;
    if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    if (msg == WM_PAINT) {
      auto* tip = reinterpret_cast<PlayerTooltip*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
      PAINTSTRUCT ps;
      HDC dc = BeginPaint(hwnd, &ps);
      RECT rect;
      GetClientRect(hwnd, &rect);
      auto brush = static_cast<HBRUSH>(GetStockObject(DC_BRUSH));
      SetDCBrushColor(dc, RGB(25, 25, 40));
      FillRect(dc, &rect, brush);
      SetDCBrushColor(dc, RGB(68, 68, 92));
      FrameRect(dc, &rect, brush);
      InflateRect(&rect, -tip->padding_, -tip->padding_);
      SetBkMode(dc, TRANSPARENT);
      SetTextColor(dc, RGB(245, 245, 250));
      SelectObject(dc, tip->font_);
      DrawTextW(dc, tip->text_.c_str(), -1, &rect, kFlags);
      EndPaint(hwnd, &ps);
      return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
  }

  static constexpr UINT kFlags = DT_LEFT | DT_WORDBREAK | DT_NOPREFIX;
  HWND owner_;
  flutter::MethodChannel<flutter::EncodableValue> channel_;
  HWND popup_ = nullptr;
  HFONT font_ = nullptr;
  UINT dpi_ = 0;
  int padding_ = 0;
  int32_t id_ = 0;
  std::wstring text_;
};

FlutterWindow::FlutterWindow(const flutter::DartProject& project)
    : project_(project) {}

FlutterWindow::~FlutterWindow() {}

bool FlutterWindow::OnCreate() {
  if (!Win32Window::OnCreate()) {
    return false;
  }

  RECT frame = GetClientArea();

  // The size here must match the window dimensions to avoid unnecessary surface
  // creation / destruction in the startup path.
  flutter_controller_ = std::make_unique<flutter::FlutterViewController>(
      frame.right - frame.left, frame.bottom - frame.top, project_);
  // Ensure that basic setup of the controller was successful.
  if (!flutter_controller_->engine() || !flutter_controller_->view()) {
    return false;
  }
  RegisterPlugins(flutter_controller_->engine());
  SetChildContent(flutter_controller_->view()->GetNativeWindow());
  player_tooltip_ = std::make_unique<PlayerTooltip>(
      GetHandle(), flutter_controller_->engine()->messenger());

  flutter_controller_->engine()->SetNextFrameCallback([&]() {
    this->Show();
  });

  // Flutter can complete the first frame before the "show window" callback is
  // registered. The following call ensures a frame is pending to ensure the
  // window is shown. It is a no-op if the first frame hasn't completed yet.
  flutter_controller_->ForceRedraw();

  return true;
}

void FlutterWindow::OnDestroy() {
  player_tooltip_.reset();
  if (flutter_controller_) {
    flutter_controller_ = nullptr;
  }

  Win32Window::OnDestroy();
}

LRESULT
FlutterWindow::MessageHandler(HWND hwnd, UINT const message,
                              WPARAM const wparam,
                              LPARAM const lparam) noexcept {
  if (player_tooltip_ &&
      (message == WM_MOVE || message == WM_SIZE || message == WM_DPICHANGED ||
       (message == WM_SHOWWINDOW && !wparam))) {
    player_tooltip_->Hide();
  }
  // Give Flutter, including plugins, an opportunity to handle window messages.
  if (flutter_controller_) {
    std::optional<LRESULT> result =
        flutter_controller_->HandleTopLevelWindowProc(hwnd, message, wparam,
                                                      lparam);
    if (result) {
      return *result;
    }
  }

  switch (message) {
    case WM_FONTCHANGE:
      flutter_controller_->engine()->ReloadSystemFonts();
      break;
  }

  return Win32Window::MessageHandler(hwnd, message, wparam, lparam);
}
