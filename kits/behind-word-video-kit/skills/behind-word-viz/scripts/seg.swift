// 用 Vision 人像分割给视频每一帧出遮罩，灰度 raw 写到 stdout（宽×高×帧），交给 ffmpeg 编码。
// 用法：swift seg.swift in.mp4 W H > out.gray
import AVFoundation
import Vision
import CoreImage
import Foundation

let args = CommandLine.arguments
let url = URL(fileURLWithPath: args[1])
let W = Int(args[2])!, H = Int(args[3])!
let asset = AVURLAsset(url: url)
let track = asset.tracks(withMediaType: .video)[0]
let reader = try! AVAssetReader(asset: asset)
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
reader.add(out)
reader.startReading()
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
let ctx = CIContext()
let stdout = FileHandle.standardOutput
var n = 0
while let sb = out.copyNextSampleBuffer(), let pb = CMSampleBufferGetImageBuffer(sb) {
    let h = VNImageRequestHandler(cvPixelBuffer: pb, options: [:])
    try? h.perform([req])
    var buf = [UInt8](repeating: 0, count: W * H)
    if let m = req.results?.first?.pixelBuffer {
        var ci = CIImage(cvPixelBuffer: m)
        ci = ci.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / ci.extent.width, y: CGFloat(H) / ci.extent.height))
        ctx.render(ci, toBitmap: &buf, rowBytes: W, bounds: CGRect(x: 0, y: 0, width: W, height: H), format: .L8, colorSpace: nil)
    }
    stdout.write(Data(buf))
    n += 1
    if n % 300 == 0 { FileHandle.standardError.write("\(n)\n".data(using: .utf8)!) }
}
FileHandle.standardError.write("done \(n)\n".data(using: .utf8)!)
