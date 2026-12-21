#include "screen_control.h"

#include <flutter/encodable_value.h>
#include <flutter/method_channel.h>
#include <flutter/standard_method_codec.h>

#include <windows.h>
#include <uiautomation.h>

#include <cctype>
#include <cwctype>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int kStopId = 1;
constexpr wchar_t kBarClass[] = L"JerryScreenBar";
constexpr wchar_t kRingClass[] = L"JerryScreenRing";

bool g_enabled = false;
HWND g_bar = nullptr;
HWND g_ring = nullptr;
std::wstring g_label = L"Jerry is watching";
IUIAutomation* g_automation = nullptr;
std::unique_ptr<flutter::MethodChannel<flutter::EncodableValue>> g_channel;

std::string WideToUtf8(const std::wstring& text) {
  if (text.empty()) {
    return "";
  }
  const int size = WideCharToMultiByte(CP_UTF8, 0, text.c_str(), -1, nullptr, 0, nullptr, nullptr);
  if (size <= 1) {
    return "";
  }
  std::string out(static_cast<size_t>(size - 1), '\0');
  WideCharToMultiByte(CP_UTF8, 0, text.c_str(), -1, out.data(), size, nullptr, nullptr);
  return out;
}

std::wstring Utf8ToWide(const std::string& text) {
  if (text.empty()) {
    return L"";
  }
  const int size = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, nullptr, 0);
  if (size <= 1) {
    return L"";
  }
  std::wstring out(static_cast<size_t>(size - 1), L'\0');
  MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, out.data(), size);
  return out;
}

const std::string* ArgString(const flutter::EncodableMap* args, const char* key) {
  if (args == nullptr) {
    return nullptr;
  }
  const auto found = args->find(flutter::EncodableValue(key));
  if (found == args->end()) {
    return nullptr;
  }
  return std::get_if<std::string>(&found->second);
}

double ArgNumber(const flutter::EncodableMap* args, const char* key) {
  if (args == nullptr) {
    return 0;
  }
  const auto found = args->find(flutter::EncodableValue(key));
  if (found == args->end()) {
    return 0;
  }
  if (const auto* as_double = std::get_if<double>(&found->second)) {
    return *as_double;
  }
  if (const auto* as_int = std::get_if<int32_t>(&found->second)) {
    return *as_int;
  }
  return 0;
}

void EnsureAutomation() {
  if (g_automation != nullptr) {
    return;
  }
  CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&g_automation));
}

void HideRing() {
  if (g_ring != nullptr) {
    DestroyWindow(g_ring);
    g_ring = nullptr;
  }
}

void HideBar() {
  if (g_bar != nullptr) {
    DestroyWindow(g_bar);
    g_bar = nullptr;
  }
}

void NotifyStop() {
  if (g_channel) {
    g_channel->InvokeMethod("screenStopped", std::make_unique<flutter::EncodableValue>());
  }
}

LRESULT CALLBACK BarProc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
  switch (message) {
    case WM_COMMAND:
      if (LOWORD(wparam) == kStopId) {
        HideRing();
        HideBar();
        NotifyStop();
      }
      return 0;
    case WM_PAINT: {
      PAINTSTRUCT paint;
      HDC dc = BeginPaint(hwnd, &paint);
      RECT rect;
      GetClientRect(hwnd, &rect);
      HBRUSH brush = CreateSolidBrush(RGB(11, 18, 24));
      FillRect(dc, &rect, brush);
      DeleteObject(brush);
      SetBkMode(dc, TRANSPARENT);
      SetTextColor(dc, RGB(61, 240, 255));
      RECT text = rect;
      text.left += 16;
      text.right -= 96;
      DrawTextW(dc, g_label.c_str(), -1, &text, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
      EndPaint(hwnd, &paint);
      return 0;
    }
    default:
      return DefWindowProc(hwnd, message, wparam, lparam);
  }
}

LRESULT CALLBACK RingProc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
  switch (message) {
    case WM_PAINT: {
      PAINTSTRUCT paint;
      HDC dc = BeginPaint(hwnd, &paint);
      RECT rect;
      GetClientRect(hwnd, &rect);
      HBRUSH fill = CreateSolidBrush(RGB(20, 18, 16));
      FillRect(dc, &rect, fill);
      DeleteObject(fill);
      HPEN pen = CreatePen(PS_SOLID, 3, RGB(61, 240, 255));
      HGDIOBJ old = SelectObject(dc, pen);
      SelectObject(dc, GetStockObject(HOLLOW_BRUSH));
      Ellipse(dc, 2, 2, rect.right - 2, rect.bottom - 2);
      Ellipse(dc, 14, 14, rect.right - 14, rect.bottom - 14);
      SelectObject(dc, old);
      DeleteObject(pen);
      EndPaint(hwnd, &paint);
      return 0;
    }
    default:
      return DefWindowProc(hwnd, message, wparam, lparam);
  }
}

void RegisterClasses() {
  static bool registered = false;
  if (registered) {
    return;
  }
  WNDCLASSW bar{};
  bar.lpfnWndProc = BarProc;
  bar.hInstance = GetModuleHandle(nullptr);
  bar.lpszClassName = kBarClass;
  bar.hCursor = LoadCursor(nullptr, IDC_ARROW);
  RegisterClassW(&bar);
  WNDCLASSW ring = bar;
  ring.lpfnWndProc = RingProc;
  ring.lpszClassName = kRingClass;
  RegisterClassW(&ring);
  registered = true;
}

void ShowBar(const std::wstring& label) {
  if (!g_enabled || label.empty()) {
    HideBar();
    return;
  }
  g_label = label;
  RegisterClasses();
  if (g_bar == nullptr) {
    g_bar = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, kBarClass, L"",
        WS_POPUP, 48, 16, 460, 52, nullptr, nullptr, GetModuleHandle(nullptr), nullptr);
    CreateWindowW(L"BUTTON", L"Stop", WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON, 360, 10, 84, 32,
                  g_bar, reinterpret_cast<HMENU>(static_cast<INT_PTR>(kStopId)), GetModuleHandle(nullptr),
                  nullptr);
    ShowWindow(g_bar, SW_SHOWNOACTIVATE);
  }
  InvalidateRect(g_bar, nullptr, TRUE);
}

void ShowRing(int x, int y) {
  if (!g_enabled) {
    return;
  }
  HideRing();
  RegisterClasses();
  constexpr int kSize = 72;
  g_ring = CreateWindowExW(
      WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED,
      kRingClass, L"", WS_POPUP, x - kSize / 2, y - kSize / 2, kSize, kSize, nullptr, nullptr,
      GetModuleHandle(nullptr), nullptr);
  SetLayeredWindowAttributes(g_ring, RGB(20, 18, 16), 0, LWA_COLORKEY);
  ShowWindow(g_ring, SW_SHOWNOACTIVATE);
}

std::string ExeName(HWND hwnd) {
  DWORD pid = 0;
  GetWindowThreadProcessId(hwnd, &pid);
  if (pid == 0) {
    return "";
  }
  HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
  if (process == nullptr) {
    return "";
  }
  wchar_t path[MAX_PATH];
  DWORD size = MAX_PATH;
  std::string name;
  if (QueryFullProcessImageNameW(process, 0, path, &size)) {
    const wchar_t* slash = wcsrchr(path, L'\\');
    name = WideToUtf8(slash == nullptr ? path : slash + 1);
  }
  CloseHandle(process);
  return name;
}

std::string WindowTitle(HWND hwnd) {
  wchar_t title[512];
  const int copied = GetWindowTextW(hwnd, title, 512);
  if (copied <= 0) {
    return "";
  }
  return WideToUtf8(std::wstring(title, title + copied));
}

std::string ControlRole(IUIAutomationElement* element) {
  CONTROLTYPEID type_id = 0;
  element->get_CurrentControlType(&type_id);
  switch (type_id) {
    case UIA_ButtonControlTypeId:
      return "button";
    case UIA_EditControlTypeId:
      return "edit";
    case UIA_DocumentControlTypeId:
      return "document";
    case UIA_TextControlTypeId:
      return "text";
    case UIA_HyperlinkControlTypeId:
      return "link";
    case UIA_CheckBoxControlTypeId:
      return "checkbox";
    case UIA_RadioButtonControlTypeId:
      return "radio";
    case UIA_ComboBoxControlTypeId:
      return "combo";
    case UIA_ListItemControlTypeId:
      return "item";
    case UIA_MenuItemControlTypeId:
      return "menu";
    case UIA_WindowControlTypeId:
      return "window";
    default:
      return "control";
  }
}

void AddNode(IUIAutomationElement* element, std::vector<flutter::EncodableValue>* nodes, int* index) {
  if (element == nullptr || nodes->size() >= 64) {
    return;
  }
  BOOL offscreen = FALSE;
  element->get_CurrentIsOffscreen(&offscreen);
  if (offscreen) {
    return;
  }
  BSTR name = nullptr;
  element->get_CurrentName(&name);
  std::wstring wide = name == nullptr ? L"" : name;
  if (name != nullptr) {
    SysFreeString(name);
  }
  RECT bounds{};
  element->get_CurrentBoundingRectangle(&bounds);
  IUIAutomationInvokePattern* invoke = nullptr;
  IUIAutomationValuePattern* value = nullptr;
  IUIAutomationScrollPattern* scroll = nullptr;
  element->GetCurrentPatternAs(UIA_InvokePatternId, IID_PPV_ARGS(&invoke));
  element->GetCurrentPatternAs(UIA_ValuePatternId, IID_PPV_ARGS(&value));
  element->GetCurrentPatternAs(UIA_ScrollPatternId, IID_PPV_ARGS(&scroll));
  const bool clickable = invoke != nullptr;
  const bool editable = value != nullptr;
  const bool scrollable = scroll != nullptr;
  BOOL password = FALSE;
  element->get_CurrentIsPassword(&password);
  if (password) {
    wide.clear();
  } else if (value != nullptr) {
    BSTR current = nullptr;
    if (SUCCEEDED(value->get_CurrentValue(&current)) && current != nullptr) {
      if (SysStringLen(current) > 0) {
        if (!wide.empty()) {
          wide += L" ";
        }
        wide += current;
      }
      SysFreeString(current);
    }
  }
  if (invoke) invoke->Release();
  if (value) value->Release();
  if (scroll) scroll->Release();
  if (wide.empty() && !clickable && !editable && !scrollable) {
    return;
  }
  if (wide.size() > 180) {
    wide.resize(180);
  }
  const std::string id = std::to_string(bounds.left) + "," + std::to_string(bounds.top) + "," +
                         std::to_string(bounds.right) + "," + std::to_string(bounds.bottom);
  flutter::EncodableMap node;
  node[flutter::EncodableValue("id")] = flutter::EncodableValue(id);
  node[flutter::EncodableValue("text")] = flutter::EncodableValue(WideToUtf8(wide));
  node[flutter::EncodableValue("left")] = flutter::EncodableValue(static_cast<double>(bounds.left));
  node[flutter::EncodableValue("top")] = flutter::EncodableValue(static_cast<double>(bounds.top));
  node[flutter::EncodableValue("right")] = flutter::EncodableValue(static_cast<double>(bounds.right));
  node[flutter::EncodableValue("bottom")] = flutter::EncodableValue(static_cast<double>(bounds.bottom));
  node[flutter::EncodableValue("clickable")] = flutter::EncodableValue(clickable);
  node[flutter::EncodableValue("editable")] = flutter::EncodableValue(editable);
  node[flutter::EncodableValue("scrollable")] = flutter::EncodableValue(scrollable);
  node[flutter::EncodableValue("password")] = flutter::EncodableValue(password == TRUE);
  node[flutter::EncodableValue("role")] = flutter::EncodableValue(ControlRole(element));
  *index += 1;
  node[flutter::EncodableValue("index")] = flutter::EncodableValue(static_cast<double>(*index));
  nodes->push_back(flutter::EncodableValue(node));
}

void Walk(IUIAutomationTreeWalker* walker, IUIAutomationElement* element, int depth,
          std::vector<flutter::EncodableValue>* nodes, int* index) {
  if (element == nullptr || walker == nullptr || depth > 8 || nodes->size() >= 64) {
    return;
  }
  AddNode(element, nodes, index);
  IUIAutomationElement* child = nullptr;
  walker->GetFirstChildElement(element, &child);
  while (child != nullptr && nodes->size() < 64) {
    Walk(walker, child, depth + 1, nodes, index);
    IUIAutomationElement* next = nullptr;
    walker->GetNextSiblingElement(child, &next);
    child->Release();
    child = next;
  }
}

flutter::EncodableValue Capture() {
  flutter::EncodableMap snap;
  snap[flutter::EncodableValue("packageName")] = flutter::EncodableValue("");
  snap[flutter::EncodableValue("appLabel")] = flutter::EncodableValue("");
  snap[flutter::EncodableValue("width")] = flutter::EncodableValue(0.0);
  snap[flutter::EncodableValue("height")] = flutter::EncodableValue(0.0);
  snap[flutter::EncodableValue("nodes")] = flutter::EncodableValue(flutter::EncodableList());
  if (!g_enabled) {
    return flutter::EncodableValue(snap);
  }
  EnsureAutomation();
  if (g_automation == nullptr) {
    return flutter::EncodableValue(snap);
  }
  HWND foreground = GetForegroundWindow();
  if (foreground == nullptr || foreground == g_bar || foreground == g_ring) {
    return flutter::EncodableValue(snap);
  }
  IUIAutomationElement* root = nullptr;
  if (FAILED(g_automation->ElementFromHandle(foreground, &root)) || root == nullptr) {
    return flutter::EncodableValue(snap);
  }
  IUIAutomationTreeWalker* walker = nullptr;
  g_automation->get_ControlViewWalker(&walker);
  std::vector<flutter::EncodableValue> nodes;
  int index = 0;
  Walk(walker, root, 0, &nodes, &index);
  if (walker) walker->Release();
  root->Release();
  RECT window{};
  GetWindowRect(foreground, &window);
  snap[flutter::EncodableValue("packageName")] = flutter::EncodableValue(ExeName(foreground));
  snap[flutter::EncodableValue("appLabel")] = flutter::EncodableValue(WindowTitle(foreground));
  snap[flutter::EncodableValue("width")] = flutter::EncodableValue(static_cast<double>(window.right - window.left));
  snap[flutter::EncodableValue("height")] = flutter::EncodableValue(static_cast<double>(window.bottom - window.top));
  snap[flutter::EncodableValue("nodes")] = flutter::EncodableValue(flutter::EncodableList(nodes.begin(), nodes.end()));
  snap[flutter::EncodableValue("windowOnly")] = flutter::EncodableValue(true);
  return flutter::EncodableValue(snap);
}

IUIAutomationElement* FindById(IUIAutomationElement* element, IUIAutomationTreeWalker* walker, const std::string& id) {
  if (element == nullptr) {
    return nullptr;
  }
  RECT bounds{};
  element->get_CurrentBoundingRectangle(&bounds);
  const std::string mine = std::to_string(bounds.left) + "," + std::to_string(bounds.top) + "," +
                           std::to_string(bounds.right) + "," + std::to_string(bounds.bottom);
  if (mine == id) {
    element->AddRef();
    return element;
  }
  if (walker == nullptr) {
    return nullptr;
  }
  IUIAutomationElement* child = nullptr;
  walker->GetFirstChildElement(element, &child);
  while (child != nullptr) {
    IUIAutomationElement* found = FindById(child, walker, id);
    IUIAutomationElement* next = nullptr;
    walker->GetNextSiblingElement(child, &next);
    child->Release();
    if (found != nullptr) {
      if (next) next->Release();
      return found;
    }
    child = next;
  }
  return nullptr;
}

void MoveOnVirtualScreen(int x, int y) {
  const int origin_x = GetSystemMetrics(SM_XVIRTUALSCREEN);
  const int origin_y = GetSystemMetrics(SM_YVIRTUALSCREEN);
  int width = GetSystemMetrics(SM_CXVIRTUALSCREEN);
  int height = GetSystemMetrics(SM_CYVIRTUALSCREEN);
  if (width < 2) {
    width = 2;
  }
  if (height < 2) {
    height = 2;
  }
  int ax = (x - origin_x) * 65535 / (width - 1);
  int ay = (y - origin_y) * 65535 / (height - 1);
  if (ax < 0) {
    ax = 0;
  }
  if (ay < 0) {
    ay = 0;
  }
  if (ax > 65535) {
    ax = 65535;
  }
  if (ay > 65535) {
    ay = 65535;
  }
  INPUT input{};
  input.type = INPUT_MOUSE;
  input.mi.dx = ax;
  input.mi.dy = ay;
  input.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK;
  SendInput(1, &input, sizeof(INPUT));
}

void ClickButton(int x, int y, DWORD down, DWORD up, int times) {
  MoveOnVirtualScreen(x, y);
  for (int i = 0; i < times; ++i) {
    INPUT inputs[2]{};
    inputs[0].type = INPUT_MOUSE;
    inputs[0].mi.dwFlags = down;
    inputs[1].type = INPUT_MOUSE;
    inputs[1].mi.dwFlags = up;
    SendInput(2, inputs, sizeof(INPUT));
    if (i + 1 < times) {
      Sleep(50);
    }
  }
}

void ClickAt(int x, int y) {
  ClickButton(x, y, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 1);
}

bool SendChord(const std::string& chord) {
  std::vector<WORD> keys;
  std::string lower = chord;
  for (auto& ch : lower) {
    ch = static_cast<char>(tolower(static_cast<unsigned char>(ch)));
  }
  size_t start = 0;
  while (start < lower.size()) {
    const size_t plus = lower.find('+', start);
    const std::string part = lower.substr(start, plus == std::string::npos ? std::string::npos : plus - start);
    WORD vk = 0;
    if (part == "ctrl" || part == "control") {
      vk = VK_CONTROL;
    } else if (part == "alt") {
      vk = VK_MENU;
    } else if (part == "shift") {
      vk = VK_SHIFT;
    } else if (part == "right") {
      vk = VK_RIGHT;
    } else if (part == "left") {
      vk = VK_LEFT;
    } else if (part == "up") {
      vk = VK_UP;
    } else if (part == "down") {
      vk = VK_DOWN;
    } else if (part == "=" || part == "plus") {
      vk = VK_OEM_PLUS;
    } else if (part == "-" || part == "minus") {
      vk = VK_OEM_MINUS;
    } else if (part.size() == 1) {
      vk = static_cast<WORD>(toupper(static_cast<unsigned char>(part[0])));
    }
    if (vk == 0) {
      return false;
    }
    keys.push_back(vk);
    if (plus == std::string::npos) {
      break;
    }
    start = plus + 1;
  }
  if (keys.empty()) {
    return false;
  }
  std::vector<INPUT> inputs;
  for (WORD vk : keys) {
    INPUT down{};
    down.type = INPUT_KEYBOARD;
    down.ki.wVk = vk;
    inputs.push_back(down);
  }
  for (auto it = keys.rbegin(); it != keys.rend(); ++it) {
    INPUT up{};
    up.type = INPUT_KEYBOARD;
    up.ki.wVk = *it;
    up.ki.dwFlags = KEYEVENTF_KEYUP;
    inputs.push_back(up);
  }
  SendInput(static_cast<UINT>(inputs.size()), inputs.data(), sizeof(INPUT));
  return true;
}

void TypeUnicode(const std::string& text) {
  const std::wstring wide = Utf8ToWide(text);
  for (size_t i = 0; i < wide.size(); ++i) {
    INPUT pair[2]{};
    pair[0].type = INPUT_KEYBOARD;
    pair[0].ki.wScan = wide[i];
    pair[0].ki.dwFlags = KEYEVENTF_UNICODE;
    pair[1].type = INPUT_KEYBOARD;
    pair[1].ki.wScan = wide[i];
    pair[1].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
    SendInput(2, pair, sizeof(INPUT));
    if (i + 1 < wide.size()) {
      Sleep(15);
    }
  }
}

std::wstring LowerWide(std::wstring text) {
  for (auto& ch : text) {
    ch = static_cast<wchar_t>(towlower(ch));
  }
  return text;
}

void Pump(int millis) {
  const DWORD until = GetTickCount() + static_cast<DWORD>(millis);
  while (GetTickCount() < until) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    Sleep(40);
  }
}

bool WindowMatches(HWND hwnd, const std::wstring& needle) {
  if (!IsWindowVisible(hwnd)) {
    return false;
  }
  DWORD pid = 0;
  GetWindowThreadProcessId(hwnd, &pid);
  if (pid == 0 || pid == GetCurrentProcessId()) {
    return false;
  }
  wchar_t title[512];
  GetWindowTextW(hwnd, title, 512);
  const std::wstring title_lower = LowerWide(title);
  const std::wstring exe = LowerWide(Utf8ToWide(ExeName(hwnd)));
  if (needle.find(L"explorer") != std::wstring::npos) {
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    return wcscmp(cls, L"CabinetWClass") == 0;
  }
  if (title_lower.find(needle) != std::wstring::npos) {
    return true;
  }
  return exe.find(needle) != std::wstring::npos;
}

BOOL CALLBACK FindLaunched(HWND hwnd, LPARAM param) {
  auto* query = reinterpret_cast<std::pair<std::wstring, HWND>*>(param);
  if (query->second == nullptr && WindowMatches(hwnd, query->first)) {
    query->second = hwnd;
    return FALSE;
  }
  return TRUE;
}

void FocusLaunched(const std::wstring& query) {
  const std::wstring needle = LowerWide(query);
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::pair<std::wstring, HWND> found(needle, nullptr);
    EnumWindows(FindLaunched, reinterpret_cast<LPARAM>(&found));
    if (found.second != nullptr) {
      AllowSetForegroundWindow(ASFW_ANY);
      const DWORD target = GetWindowThreadProcessId(found.second, nullptr);
      const DWORD self = GetCurrentThreadId();
      AttachThreadInput(self, target, TRUE);
      ShowWindow(found.second, SW_RESTORE);
      SetForegroundWindow(found.second);
      AttachThreadInput(self, target, FALSE);
      return;
    }
    Pump(200);
  }
}

bool Perform(const std::string& kind, const std::string& node_id, const std::string& text, double x, double y) {
  if (!g_enabled) {
    return false;
  }
  if (kind == "highlight") {
    ShowRing(static_cast<int>(x), static_cast<int>(y));
    return true;
  }
  if (kind == "clear") {
    HideRing();
    HideBar();
    return true;
  }
  if (kind == "tap") {
    EnsureAutomation();
    HWND foreground = GetForegroundWindow();
    IUIAutomationElement* root = nullptr;
    if (g_automation && foreground && SUCCEEDED(g_automation->ElementFromHandle(foreground, &root)) && root) {
      IUIAutomationTreeWalker* walker = nullptr;
      g_automation->get_ControlViewWalker(&walker);
      IUIAutomationElement* target = FindById(root, walker, node_id);
      bool invoked = false;
      if (target) {
        IUIAutomationInvokePattern* invoke = nullptr;
        target->GetCurrentPatternAs(UIA_InvokePatternId, IID_PPV_ARGS(&invoke));
        if (invoke) {
          invoked = SUCCEEDED(invoke->Invoke());
          invoke->Release();
        }
        if (!invoked) {
          IUIAutomationTogglePattern* toggle = nullptr;
          target->GetCurrentPatternAs(UIA_TogglePatternId, IID_PPV_ARGS(&toggle));
          if (toggle) {
            invoked = SUCCEEDED(toggle->Toggle());
            toggle->Release();
          }
        }
        target->Release();
      }
      if (walker) walker->Release();
      root->Release();
      if (invoked) {
        return true;
      }
    }
    ClickAt(static_cast<int>(x), static_cast<int>(y));
    return true;
  }
  if (kind == "double_click") {
    ClickButton(static_cast<int>(x), static_cast<int>(y), MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 2);
    return true;
  }
  if (kind == "right_click") {
    ClickButton(static_cast<int>(x), static_cast<int>(y), MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, 1);
    return true;
  }
  if (kind == "key") {
    return SendChord(text);
  }
  if (kind == "type") {
    EnsureAutomation();
    HWND foreground = GetForegroundWindow();
    IUIAutomationElement* root = nullptr;
    if (g_automation == nullptr || foreground == nullptr ||
        FAILED(g_automation->ElementFromHandle(foreground, &root)) || root == nullptr) {
      return false;
    }
    IUIAutomationTreeWalker* walker = nullptr;
    g_automation->get_ControlViewWalker(&walker);
    IUIAutomationElement* target = FindById(root, walker, node_id);
    bool typed = false;
    if (target) {
      IUIAutomationValuePattern* value = nullptr;
      target->GetCurrentPatternAs(UIA_ValuePatternId, IID_PPV_ARGS(&value));
      if (value) {
        const std::wstring wide = Utf8ToWide(text);
        BSTR bstr = SysAllocString(wide.c_str());
        typed = SUCCEEDED(value->SetValue(bstr));
        SysFreeString(bstr);
        value->Release();
      }
      target->Release();
    }
    if (walker) walker->Release();
    root->Release();
    if (!typed && !text.empty()) {
      TypeUnicode(text);
      return true;
    }
    return typed;
  }
  if (kind == "scroll") {
    EnsureAutomation();
    HWND foreground = GetForegroundWindow();
    IUIAutomationElement* root = nullptr;
    if (g_automation == nullptr || foreground == nullptr ||
        FAILED(g_automation->ElementFromHandle(foreground, &root)) || root == nullptr) {
      return false;
    }
    IUIAutomationScrollPattern* scroll = nullptr;
    root->GetCurrentPatternAs(UIA_ScrollPatternId, IID_PPV_ARGS(&scroll));
    bool moved = false;
    if (scroll) {
      const ScrollAmount amount = text == "up" ? ScrollAmount_LargeDecrement : ScrollAmount_LargeIncrement;
      moved = SUCCEEDED(scroll->Scroll(ScrollAmount_NoAmount, amount));
      scroll->Release();
    }
    root->Release();
    if (!moved) {
      RECT rect{};
      if (GetWindowRect(foreground, &rect)) {
        MoveOnVirtualScreen((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2);
      }
      INPUT wheel{};
      wheel.type = INPUT_MOUSE;
      wheel.mi.dwFlags = MOUSEEVENTF_WHEEL;
      wheel.mi.mouseData = text == "up" ? static_cast<DWORD>(WHEEL_DELTA) : static_cast<DWORD>(-WHEEL_DELTA);
      moved = SendInput(1, &wheel, sizeof(INPUT)) == 1;
    }
    return moved;
  }
  if (kind == "open_app" || kind == "switch_app") {
    const std::wstring wide = Utf8ToWide(text);
    if (wide.empty()) {
      return false;
    }
    const std::wstring params = L"/c start \"\" \"" + wide + L"\"";
    const HINSTANCE launched = ShellExecuteW(nullptr, L"open", L"cmd.exe", params.c_str(), nullptr, SW_HIDE);
    if (reinterpret_cast<INT_PTR>(launched) <= 32) {
      return false;
    }
    FocusLaunched(wide);
    return true;
  }
  return false;
}

void Handle(const flutter::MethodCall<flutter::EncodableValue>& call,
            std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result) {
  const auto* args = std::get_if<flutter::EncodableMap>(call.arguments());
  if (call.method_name() == "screenPermitted") {
    EnsureAutomation();
    result->Success(flutter::EncodableValue(g_automation != nullptr));
    return;
  }
  if (call.method_name() == "setScreenEnabled") {
    g_enabled = false;
    if (args != nullptr) {
      const auto found = args->find(flutter::EncodableValue("enabled"));
      if (found != args->end()) {
        if (const auto* flag = std::get_if<bool>(&found->second)) {
          g_enabled = *flag;
        }
      }
    }
    if (!g_enabled) {
      HideRing();
      HideBar();
    }
    result->Success(flutter::EncodableValue(g_enabled));
    return;
  }
  if (call.method_name() == "screenCapture") {
    result->Success(Capture());
    return;
  }
  if (call.method_name() == "screenFrame") {
    result->Success();
    return;
  }
  if (call.method_name() == "screenIndicator") {
    const std::string* label = ArgString(args, "label");
    if (label == nullptr || label->empty()) {
      HideBar();
    } else {
      ShowBar(Utf8ToWide(*label));
    }
    result->Success(flutter::EncodableValue(true));
    return;
  }
  if (call.method_name() == "screenStop") {
    HideRing();
    HideBar();
    result->Success(flutter::EncodableValue(true));
    return;
  }
  if (call.method_name() == "screenPerform") {
    const std::string* kind = ArgString(args, "kind");
    const std::string* node_id = ArgString(args, "nodeId");
    const std::string* text = ArgString(args, "text");
    const bool ok = Perform(kind == nullptr ? "" : *kind, node_id == nullptr ? "" : *node_id,
                            text == nullptr ? "" : *text, ArgNumber(args, "x"), ArgNumber(args, "y"));
    result->Success(flutter::EncodableValue(ok));
    return;
  }
  result->NotImplemented();
}

}  // namespace

constexpr int kHotkeyId = 7;
HWND g_hotkey = nullptr;

LRESULT CALLBACK HotkeyProc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
  if (message == WM_HOTKEY && g_channel) {
    g_channel->InvokeMethod("hotkeyPressed", std::make_unique<flutter::EncodableValue>());
    return 0;
  }
  return DefWindowProcW(hwnd, message, wparam, lparam);
}

void RegisterHotkey() {
  static bool registered = false;
  if (!registered) {
    WNDCLASSW window{};
    window.lpfnWndProc = HotkeyProc;
    window.hInstance = GetModuleHandle(nullptr);
    window.lpszClassName = L"JerryHotkey";
    RegisterClassW(&window);
    registered = true;
  }
  if (g_hotkey == nullptr) {
    g_hotkey = CreateWindowExW(0, L"JerryHotkey", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, nullptr, GetModuleHandle(nullptr), nullptr);
  }
  if (g_hotkey != nullptr) {
    RegisterHotKey(g_hotkey, kHotkeyId, MOD_CONTROL | MOD_ALT, 0x4A);
  }
}

void PrepareWindowsDpi() {
  HMODULE user = GetModuleHandleW(L"user32.dll");
  if (user == nullptr) {
    return;
  }
  using SetContext = BOOL(WINAPI*)(HANDLE);
  auto set_context = reinterpret_cast<SetContext>(GetProcAddress(user, "SetProcessDpiAwarenessContext"));
  if (set_context != nullptr) {
    set_context(reinterpret_cast<HANDLE>(static_cast<INT_PTR>(-4)));
  }
}

void RegisterScreenControl(flutter::BinaryMessenger* messenger) {
  PrepareWindowsDpi();
  g_channel = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
      messenger, "jerry/screen", &flutter::StandardMethodCodec::GetInstance());
  g_channel->SetMethodCallHandler(Handle);
  RegisterHotkey();
}

void ShutdownScreenControl() {
  if (g_hotkey != nullptr) {
    UnregisterHotKey(g_hotkey, kHotkeyId);
    DestroyWindow(g_hotkey);
    g_hotkey = nullptr;
  }
  HideRing();
  HideBar();
  g_enabled = false;
  if (g_channel) {
    g_channel->SetMethodCallHandler(nullptr);
    g_channel.reset();
  }
  if (g_automation) {
    g_automation->Release();
    g_automation = nullptr;
  }
}
