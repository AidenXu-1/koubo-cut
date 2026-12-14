// HLG/HDR → SDR BT.709（用 AVFoundation 的色调映射，跟剪映/相册看到的一致）
import AVFoundation
let a = CommandLine.arguments
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let out = URL(fileURLWithPath: a[2]); try? FileManager.default.removeItem(at: out)
let sem = DispatchSemaphore(value: 0)
Task {
  let vc = try await AVMutableVideoComposition.videoComposition(withPropertiesOf: asset)
  vc.colorPrimaries = AVVideoColorPrimaries_ITU_R_709_2
  vc.colorTransferFunction = AVVideoTransferFunction_ITU_R_709_2
  vc.colorYCbCrMatrix = AVVideoYCbCrMatrix_ITU_R_709_2
  let ex = AVAssetExportSession(asset: asset, presetName: (a.count > 3 && a[3] == "hevc" ? AVAssetExportPresetHEVCHighestQuality : AVAssetExportPresetHighestQuality))!
  if a.count > 5, let st = Double(a[4]), let du = Double(a[5]) {   // 帧精确截取，音画同一时间范围
    ex.timeRange = CMTimeRange(start: CMTime(seconds: st, preferredTimescale: 600), duration: CMTime(seconds: du, preferredTimescale: 600))
  }
  ex.videoComposition = vc; ex.outputURL = out; ex.outputFileType = out.pathExtension == "mov" ? .mov : .mp4
  await ex.export()
  print(ex.status == .completed ? "ok" : "fail \(String(describing: ex.error))")
  sem.signal()
}
sem.wait()
