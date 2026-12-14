// 用 macOS Vision 逐帧找人脸:输入一个 jpg 目录(文件名按时间排序),输出每帧所有人脸框(归一化,原点左上)
// 用法: faces <帧目录> > faces.jsonl     每行: {"f":"00001.jpg","faces":[[cx,cy,w,h],...]}
import Foundation
import Vision
import AppKit

let dir = CommandLine.arguments[1]
let files = try! FileManager.default.contentsOfDirectory(atPath: dir).filter { $0.hasSuffix(".jpg") }.sorted()
for f in files {
    guard let img = NSImage(contentsOfFile: dir + "/" + f),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
    let req = VNDetectFaceRectanglesRequest()
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    let boxes = (req.results ?? []).map { r -> [Double] in
        let b = r.boundingBox  // Vision 原点在左下
        return [Double(b.midX), Double(1 - b.midY), Double(b.width), Double(b.height)]
    }
    let data = try! JSONSerialization.data(withJSONObject: ["f": f, "faces": boxes])
    print(String(data: data, encoding: .utf8)!)
}
