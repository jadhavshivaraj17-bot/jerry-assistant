import Cocoa
import EventKit
import FlutterMacOS

@main
class AppDelegate: FlutterAppDelegate {
  let eventStore = EKEventStore()

  override func applicationDidFinishLaunching(_ notification: Notification) {
    if let controller = mainFlutterWindow?.contentViewController as? FlutterViewController {
      let channel = FlutterMethodChannel(name: "jerry/device", binaryMessenger: controller.engine.binaryMessenger)
      channel.setMethodCallHandler { [weak self] call, result in
        guard let self = self else {
          result(FlutterMethodNotImplemented)
          return
        }
        switch call.method {
        case "requestCalendar":
          self.requestCalendar(result: result)
        case "listCalendar":
          result(self.listCalendar())
        case "addCalendar":
          let args = call.arguments as? [String: Any]
          let title = args?["title"] as? String ?? ""
          let start = (args?["startMillis"] as? NSNumber)?.int64Value ?? 0
          self.addCalendar(title: title, startMillis: start, result: result)
        default:
          result(FlutterMethodNotImplemented)
        }
      }
    }
    super.applicationDidFinishLaunching(notification)
  }

  override func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
    return true
  }

  override func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool {
    return true
  }

  private func requestCalendar(result: @escaping FlutterResult) {
    if #available(macOS 14.0, *) {
      eventStore.requestFullAccessToEvents { granted, _ in
        DispatchQueue.main.async { result(granted) }
      }
    } else {
      eventStore.requestAccess(to: .event) { granted, _ in
        DispatchQueue.main.async { result(granted) }
      }
    }
  }

  private func listCalendar() -> [[String: Any]] {
    let start = Date()
    let end = Calendar.current.date(byAdding: .day, value: 14, to: start) ?? start
    let predicate = eventStore.predicateForEvents(withStart: start, end: end, calendars: nil)
    return eventStore.events(matching: predicate).prefix(20).map { event in
      [
        "title": event.title ?? "",
        "startMillis": Int64(event.startDate.timeIntervalSince1970 * 1000),
      ]
    }
  }

  private func addCalendar(title: String, startMillis: Int64, result: FlutterResult) {
    let event = EKEvent(eventStore: eventStore)
    event.title = title
    event.startDate = Date(timeIntervalSince1970: Double(startMillis) / 1000)
    event.endDate = event.startDate.addingTimeInterval(30 * 60)
    event.calendar = eventStore.defaultCalendarForNewEvents
    do {
      try eventStore.save(event, span: .thisEvent)
      result(true)
    } catch {
      result(FlutterError(code: "calendar", message: error.localizedDescription, details: nil))
    }
  }
}
