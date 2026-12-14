// 只操作已打开且能从辅助功能读回本地文档路径的剪映草稿。没有坐标兜底。
import AppKit
import ApplicationServices
import Foundation

struct Blocked: Error {
    let message: String
}

func attr(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
}

func elements(_ element: AXUIElement, _ name: String) -> [AXUIElement] {
    attr(element, name) as? [AXUIElement] ?? []
}

func element(_ owner: AXUIElement, _ name: String) -> AXUIElement? {
    guard let value = attr(owner, name), CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}

func string(_ owner: AXUIElement, _ name: String) -> String {
    if let value = attr(owner, name) as? String { return value }
    if let value = attr(owner, name) as? NSNumber { return value.stringValue }
    return ""
}

func labels(_ item: AXUIElement) -> [String] {
    ["AXTitle", "AXDescription", "AXHelp", "AXIdentifier"].map { string(item, $0) }.filter { !$0.isEmpty }
}

func normalize(_ text: String) -> String {
    text.lowercased().replacingOccurrences(of: " ", with: "")
        .replacingOccurrences(of: "×", with: "x").replacingOccurrences(of: "…", with: "")
        .replacingOccurrences(of: "...", with: "")
}

func descendants(_ item: AXUIElement) -> [AXUIElement] {
    var result = [item]
    var index = 0
    while index < result.count && result.count < 1000 {
        result.append(contentsOf: elements(result[index], "AXChildren"))
        index += 1
    }
    return result
}

func isNamed(_ item: AXUIElement, _ titles: [String]) -> Bool {
    let names = Set(titles.map(normalize))
    return labels(item).contains { names.contains(normalize($0)) }
}

func unique(_ scope: AXUIElement, _ roles: [String], _ names: [String], _ label: String) throws -> AXUIElement {
    let found = descendants(scope).filter { roles.contains(string($0, "AXRole")) && isNamed($0, names) }
    guard found.count == 1 else { throw Blocked(message: "剪映界面未暴露唯一的「\(label)」，请在剪映界面自行导出后复核。") }
    return found[0]
}

func press(_ item: AXUIElement, _ label: String) throws {
    guard AXUIElementPerformAction(item, kAXPressAction as CFString) == .success else {
        throw Blocked(message: "剪映未接受辅助功能操作「\(label)」。")
    }
}

func setText(_ item: AXUIElement, _ value: String, _ label: String) throws {
    var canSet: DarwinBoolean = false
    guard AXUIElementIsAttributeSettable(item, kAXValueAttribute as CFString, &canSet) == .success,
          canSet.boolValue,
          AXUIElementSetAttributeValue(item, kAXValueAttribute as CFString, value as CFString) == .success,
          string(item, "AXValue") == value else {
        throw Blocked(message: "剪映未能写入并读回「\(label)」。")
    }
}

func documentOf(_ window: AXUIElement) -> URL? {
    if let url = attr(window, "AXDocument") as? URL, url.isFileURL {
        return url.resolvingSymlinksInPath().standardizedFileURL
    }
    let text = string(window, "AXDocument")
    let url = text.hasPrefix("/") ? URL(fileURLWithPath: text) : URL(string: text)
    guard let url, url.isFileURL else { return nil }
    return url.resolvingSymlinksInPath().standardizedFileURL
}

func getWindow(_ scope: AXUIElement, draft: URL, timeline: String) -> AXUIElement? {
    let selected = draft.appendingPathComponent("Timelines").appendingPathComponent(timeline)
    let paths = [
        draft.path, draft.appendingPathComponent("draft_info.json").path,
        draft.appendingPathComponent("draft_content.json").path,
        selected.appendingPathComponent("draft_info.json").path,
        selected.appendingPathComponent("draft_content.json").path,
    ]
    let windows = elements(scope, "AXWindows").filter { window in
        documentOf(window).map { paths.contains($0.path) } ?? false
    }
    return windows.count == 1 ? windows[0] : nil
}

func findExportPanel(_ app: AXUIElement, editor: AXUIElement) -> AXUIElement? {
    let windows = elements(app, "AXWindows") + elements(editor, "AXSheets")
    let matching = windows.filter {
        isNamed($0, ["导出", "导出视频", "Export", "Export Video"])
        && descendants($0).contains(where: { isNamed($0, ["分辨率", "Resolution"]) })
    }
    // A panel can be listed twice, as both a sheet and a window.
    let unique = matching.reduce(into: [AXUIElement]()) { values, item in
        if !values.contains(where: { CFEqual($0, item) }) { values.append(item) }
    }
    return unique.count == 1 ? unique[0] : nil
}

func select(panel: AXUIElement, labels names: [String], values: [String], label: String) throws {
    let roles = ["AXPopUpButton", "AXComboBox", "AXButton"]
    let desired = Set(values.map(normalize))
    let control = try unique(panel, roles, names, label)
    if desired.contains(normalize(string(control, "AXValue"))) { return }
    try press(control, label)
    Thread.sleep(forTimeInterval: 0.3)
    let option = try unique(control, ["AXMenuItem", "AXStaticText", "AXButton", "AXRow"], values, label)
    try press(option, label)
    Thread.sleep(forTimeInterval: 0.25)
    let current = try unique(panel, roles, names, label)
    guard desired.contains(normalize(string(current, "AXValue"))) else {
        throw Blocked(message: "无法读回剪映的「\(label)」设置，未开始导出。")
    }
}

func export() throws {
    let argv = CommandLine.arguments
    guard argv.count == 7, let width = Int(argv[3]), let height = Int(argv[4]), let fps = Double(argv[5]) else {
        throw Blocked(message: "桌面导出参数缺失")
    }
    guard AXIsProcessTrusted() else {
        throw Blocked(message: "当前工具没有 macOS 辅助功能权限。请从剪映界面导出，再用 --verify 复核。")
    }
    guard let application = NSWorkspace.shared.frontmostApplication,
          application.bundleIdentifier == "com.lemon.lvpro" else {
        throw Blocked(message: "先在剪映前台打开准确的已验收独立草稿。工具不会替你切换当前工程。")
    }
    let app = AXUIElementCreateApplication(application.processIdentifier)
    AXUIElementSetMessagingTimeout(app, 2)
    let draft = URL(fileURLWithPath: argv[1], isDirectory: true).resolvingSymlinksInPath().standardizedFileURL
    guard let editor = getWindow(app, draft: draft, timeline: argv[6]) else {
        throw Blocked(message: "无法从剪映窗口读回已验收草稿的本地文档路径。请手动导出并用 --verify。")
    }
    var exportPanel = findExportPanel(app, editor: editor)
    if exportPanel == nil {
        guard let focused = element(app, "AXFocusedWindow"), CFEqual(focused, editor) else {
            throw Blocked(message: "已验收草稿并非剪映当前活动窗口，未打开导出面板。")
        }
        guard let menu = element(app, kAXMenuBarAttribute as String) else { throw Blocked(message: "剪映菜单不可用") }
        let file = try unique(menu, ["AXMenuBarItem"], ["文件", "File"], "文件")
        try press(file, "文件")
        let command = try unique(file, ["AXMenuItem"], ["导出", "导出视频", "Export", "Export Video"], "导出")
        try press(command, "导出")
        for _ in 0..<20 {
            Thread.sleep(forTimeInterval: 0.25)
            exportPanel = findExportPanel(app, editor: editor)
            if exportPanel != nil { break }
        }
    }
    guard let panel = exportPanel else { throw Blocked(message: "无法识别剪映本地视频导出窗口。") }
    let knownSheet = elements(editor, "AXSheets").contains { CFEqual($0, panel) }
    let editorWindows = elements(app, "AXWindows").filter { documentOf($0) != nil }
    guard knownSheet || (editorWindows.count == 1 && CFEqual(editorWindows[0], editor)) else {
        throw Blocked(message: "无法把导出窗口唯一归属到已验收草稿，未开始导出。")
    }
    let short = min(width, height)
    let resolution = [1080: "1080P", 1440: "2K", 2160: "4K", 4320: "8K", 720: "720P", 480: "480P"][short]
    guard let resolution else { throw Blocked(message: "桌面导出无法核对所选分辨率档位。") }
    try select(panel: panel, labels: ["分辨率", "Resolution"],
               values: [resolution, "\(width)×\(height)"], label: "分辨率")
    try select(panel: panel, labels: ["格式", "Format", "视频格式"],
               values: ["MP4"], label: "格式")
    let fpsText = fps.rounded() == fps ? String(format: "%.0f", fps) : String(fps)
    try select(panel: panel, labels: ["帧率", "Frame rate", "帧速率"],
               values: [fpsText, "\(fpsText)fps", "\(fpsText) 帧每秒"], label: "帧率")
    let output = URL(fileURLWithPath: argv[2])
    let folder = try unique(panel, ["AXTextField", "AXComboBox"], ["导出位置", "导出至", "保存位置", "保存至", "Export to", "Save to"], "保存位置")
    let name = try unique(panel, ["AXTextField"], ["文件名", "名称", "视频名称", "File name", "Name", "Export name"], "文件名")
    try setText(folder, output.deletingLastPathComponent().path, "保存位置")
    try setText(name, output.deletingPathExtension().lastPathComponent, "文件名")
    guard NSWorkspace.shared.frontmostApplication?.processIdentifier == application.processIdentifier,
          getWindow(app, draft: draft, timeline: argv[6]) != nil,
          findExportPanel(app, editor: editor).map({ CFEqual($0, panel) }) == true else {
        throw Blocked(message: "导出前剪映窗口或草稿变了，操作已停止。")
    }
    let button = try unique(panel, ["AXButton"], ["导出", "Export"], "确认导出")
    try press(button, "确认导出")
    print("已向剪映提交本地导出，等待视频文件与校验")
}

do {
    try export()
} catch let error as Blocked {
    FileHandle.standardError.write(Data((error.message + "\n").utf8))
    exit(1)
} catch {
    FileHandle.standardError.write(Data(("剪映导出失败：\(error)\n").utf8))
    exit(1)
}
