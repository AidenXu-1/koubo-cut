/**
 * 每条片的基础参数(scripts/new_project.sh 会自动填好前三项,人脸坐标要按抽帧结果手改)。
 */
export const AROLL_FILE = "aroll.mp4"; // public/ 下的口播原片(硬链接,不要用符号链接)
export const FPS = 30;
export const DURATION_FRAMES = 1701; // = 原片秒数 × 30,向下取整

/** 人脸中心在原片里的像素坐标:决定 SPLIT 竖窗 / PIP 圆窗 / SIDE 偏移时取景对准哪里 */
export const FACE_X = 538;
export const FACE_Y = 1096;
