// 一次打包,批量出帧拼联系表:node qa.mjs <秒> <秒> ...  或  node qa.mjs range <起> <止> <步长>
// 产出 _work/qa/<帧号>.jpg、sheet_00.jpg…(每张 6×2 格)、manifest.json(闸门据此核对覆盖范围)
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
let secs = [];
if (args[0] === "range") {
  const [a, b, s] = args.slice(1).map(Number);
  for (let t = a; t <= b + 1e-6; t += s) secs.push(+t.toFixed(2));
} else secs = args.map(Number);
const out = path.resolve("_work/qa");
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
// 盘小:打包会把 public 整个复制进临时目录(aroll.mp4 近 2G),这里用一份全是符号链接的 public 代替
const qaPub = path.resolve("_work/qa_public");
fs.rmSync(qaPub, { recursive: true, force: true });
fs.mkdirSync(qaPub, { recursive: true });
for (const f of fs.readdirSync("public")) fs.symlinkSync(path.resolve("public", f), path.join(qaPub, f));
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts"), publicDir: qaPub });
// 渲染服务不认符号链接:文件换成硬链接(同一块盘,不占空间),文件夹按实际内容复制(都很小)
const bp = path.join(serveUrl, "public");
for (const f of fs.readdirSync(bp)) {
  const d = path.join(bp, f);
  if (!fs.lstatSync(d).isSymbolicLink()) continue;
  const real = fs.realpathSync(d);
  fs.unlinkSync(d);
  if (fs.statSync(real).isDirectory()) fs.cpSync(real, d, { recursive: true, dereference: true });
  else fs.linkSync(real, d);
}
const composition = await selectComposition({ serveUrl, id: process.env.COMP || "Main" });
const frames = [...new Set(secs.map((s) => Math.min(composition.durationInFrames - 1, Math.round(s * 30))))].sort((a, b) => a - b);
for (const frame of frames) {
  await renderStill({ composition, serveUrl, frame, output: `${out}/${String(frame).padStart(5, "0")}.jpg`, imageFormat: "jpeg", jpegQuality: 80, scale: 0.4 });
  process.stdout.write(".");
}
fs.writeFileSync(`${out}/manifest.json`, JSON.stringify({ comp: composition.id, frames }));
// 直接运行时用工具包 setup.sh 建的 .venv 里的 python3(渲染助手的子进程不转,它用自己在仓库外的环境)
const venvBin = !process.env.RENDER_HELPER && fs.existsSync(".pack_assets") ? path.resolve(fs.readFileSync(".pack_assets", "utf8").trim(), "../../../.venv/bin") : "";
if (venvBin && fs.existsSync(path.join(venvBin, "python3"))) process.env.PATH = `${venvBin}${path.delimiter}${process.env.PATH}`;
execSync(`python3 - <<'PY'
from PIL import Image, ImageDraw
import glob
fs=sorted(glob.glob('${out}/[0-9]*.jpg'))
w,h=432,768; cols,rows=6,2
for page in range(0,len(fs),cols*rows):
    S=Image.new('RGB',(w*cols,h*rows),'black')
    for i,f in enumerate(fs[page:page+cols*rows]):
        im=Image.open(f).convert('RGB').resize((w,h)); d=ImageDraw.Draw(im); t=int(f.split('/')[-1][:5])/30
        d.rectangle([0,0,90,26],fill=(0,0,0)); d.text((6,6),f'{t:.1f}s',fill=(255,236,138))
        S.paste(im,((i%cols)*w,(i//cols)*h))
    S.save('${out}/sheet_%02d.jpg'%(page//(cols*rows)),quality=82)
PY`);
console.log("\nsheets:", `${out}/sheet_*.jpg`);
