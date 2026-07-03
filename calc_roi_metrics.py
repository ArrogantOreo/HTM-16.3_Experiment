#!/usr/bin/env python
import numpy as np
import cv2
from skimage.metrics import structural_similarity as ssim
import os
import openpyxl

def read_y_component(file_handle, width, height):
    """从 YUV 4:2:0 文件中读取一帧的 Y 通道数据"""
    y_size = width * height
    y_raw = file_handle.read(y_size)
    if not y_raw:
        return None
    file_handle.seek(y_size // 2, os.SEEK_CUR) 
    y_data = np.frombuffer(y_raw, dtype=np.uint8)
    return y_data.reshape((height, width))

def load_dynamic_mask(txt_path, width, height):
    """读取 txt 矩阵并还原为像素级布尔掩码"""
    matrix = np.loadtxt(txt_path)
    grid_h, grid_w = matrix.shape
    
    # 自动推断当前是 64x64 (CTU) 还是 8x8 (CU) 的划分粒度
    block_size = 64 if grid_w == 25 else 8
    
    # 利用 numpy.repeat 高效地将低分辨率矩阵放大到像素级别
    expanded_mask = np.repeat(np.repeat(matrix, block_size, axis=0), block_size, axis=1)
    
    # 裁剪掉超出的边缘（比如 15x64=960，裁剪回 900）
    pixel_mask = expanded_mask[:height, :width]
    return pixel_mask.astype(bool)

def get_masked_metrics(img1, img2, mask):
    """计算基于掩码区域的 PSNR 和 SSIM"""
    if not np.any(mask):
        return None, None
        
    # 1. 计算 Masked PSNR
    mse = np.mean((img1[mask].astype(float) - img2[mask].astype(float)) ** 2)
    if mse == 0:
        psnr_val = 99.99 
    else:
        psnr_val = 10 * np.log10(255**2 / mse)
        
    # 2. 计算 Masked SSIM
    _, ssim_map = ssim(img1, img2, data_range=255, full=True)
    ssim_val = np.mean(ssim_map[mask])
    
    return psnr_val, ssim_val

def calculate_roi_metrics(orig_file, recon_file, label_dir, width, height, frames):
    psnr_list = []
    ssim_list = []
    
    with open(orig_file, 'rb') as f_orig, open(recon_file, 'rb') as f_recon:
        for i in range(frames):
            y_orig = read_y_component(f_orig, width, height)
            y_recon = read_y_component(f_recon, width, height)
            
            if y_orig is None or y_recon is None:
                break
                
            txt_path = os.path.join(label_dir, f"frame_{i:04d}.txt")
            if not os.path.exists(txt_path):
                print(f"[警告] 找不到标签文件 {txt_path}，已跳过该帧")
                continue
                
            roi_mask = load_dynamic_mask(txt_path, width, height)
            frame_psnr, frame_ssim = get_masked_metrics(y_orig, y_recon, roi_mask)
            
            if frame_psnr is not None:
                psnr_list.append(frame_psnr)
                ssim_list.append(frame_ssim)
                print(f"Frame {i:04d} | ROI 面积: {np.sum(roi_mask)} 像素 | ROI Y-PSNR: {frame_psnr:.4f} dB | ROI Y-SSIM: {frame_ssim:.4f}")
            else:
                print(f"Frame {i:04d} | 未检测到 ROI，跳过画质计算。")
                
    avg_psnr = np.mean(psnr_list) if psnr_list else 0
    avg_ssim = np.mean(ssim_list) if ssim_list else 0
    return avg_psnr, avg_ssim

def write_to_excel(excel_path, qp, scheme, psnr_val, ssim_val, section_mode):
    """将数据写入或更新到 Excel 文件中，支持按区域块(Section)写入"""
    if not os.path.exists(excel_path):
        wb = openpyxl.Workbook()
        wb.save(excel_path)
    
    wb = openpyxl.load_workbook(excel_path)
    ws = wb.active
    
    # --- 核心：寻找指定区域的起始行 ---
    start_row = 1
    if section_mode == "8x8":
        # 遍历全表，寻找包含 "8x8" 关键字的表头行
        for r in range(1, ws.max_row + 1):
            for c in range(1, 10):
                cell_val = ws.cell(row=r, column=c).value
                if cell_val and '8x8' in str(cell_val):
                    start_row = r
                    break
            if start_row > 1:
                break
                
        # 自动帮你把 A 列空缺的 QP 标签填上 (对应截图第 9~12 行)
        if start_row > 1:
            qps = [22, 27, 32, 37]
            for idx, q in enumerate(qps):
                row_idx = start_row + 1 + idx
                if not ws.cell(row=row_idx, column=1).value:
                    ws.cell(row=row_idx, column=1, value=f"QP={q}")
                    
    # --- 在该区域下寻找对应的 QP 行 ---
    target_row = None
    # 只在 start_row 之后的范围寻找当前 QP
    for row in range(start_row, ws.max_row + 5):
        cell_val = ws.cell(row=row, column=1).value
        if cell_val is not None and str(cell_val).strip() == f"QP={qp}":
            target_row = row
            break
            
    # 如果没找到，就在表格末尾加一行
    if target_row is None:
        target_row = ws.max_row + 1
        ws.cell(row=target_row, column=1, value=f"QP={qp}")
        
    # --- 精准填入数据，绝不碰码率列 ---
    if scheme == 'Baseline':
        ws.cell(row=target_row, column=2, value=round(psnr_val, 4))
        ws.cell(row=target_row, column=3, value=round(ssim_val, 4))
        print(f"[写入成功] Baseline (QP={qp}): PSNR={psnr_val:.4f}, SSIM={ssim_val:.4f} 已更新至 {section_mode} 区域。")
    elif scheme == 'ROI':
        ws.cell(row=target_row, column=6, value=round(psnr_val, 4))
        ws.cell(row=target_row, column=7, value=round(ssim_val, 4))
        print(f"[写入成功] ROI方案 (QP={qp}): PSNR={psnr_val:.4f}, SSIM={ssim_val:.4f} 已更新至 {section_mode} 区域。")
        
    wb.save(excel_path)

if __name__ == "__main__":
    # ================= 配置区 =================
    
    # 1. 每次测新的 QP，修改这里！
    CURRENT_QP = 37
    
    # 👇 新增：你要将数据写到 Excel 的哪个区域？(可选: "64x64" 或 "8x8")
    SECTION = "8x8"
    
    # 2. 完全无损的原始 YUV 视频
    ORIGINAL_YUV = "/home/nex/Autonomous_Driving_Video_Coding/yuv_multiview_outputs/scene-0061_CAM_FRONT_12fps.yuv"
    
    # 3. 动态拼接路径
    # (如果你的 8x8 重建文件改名了，比如加了 _8x8 后缀，请在这里修改文件名！)
    BASELINE_RECON_YUV = f"/home/nex/Autonomous_Driving_Video_Coding/HTM/HTM-16.3_Backup/different_qp/QP={CURRENT_QP}/scene-0061_CAM_FRONT_baseline_recon_QP{CURRENT_QP}.yuv"
    ROI_RECON_YUV = f"/home/nex/Autonomous_Driving_Video_Coding/HTM/HTM-16.3_Experiment/8x8_different_qp/QP={CURRENT_QP}/scene-0061_CAM_FRONT_ROI_juxing_QP{CURRENT_QP}_8x8.yuv"
    
    # 4. 指定你的 txt 标签文件夹路径
    LABEL_DIR = "/home/nex/Autonomous_Driving_Video_Coding/ROI/roi_labels_8x8"
    
    # 5. Excel 文件的保存路径
    EXCEL_FILE = "PSNR_SSIM_码率.xlsx"
    
    # 6. 视频属性参数
    WIDTH = 1600
    HEIGHT = 900
    FRAMES_TO_TEST = 5 
    
    # ================= 执行区 =================
    print(f"========== 开始处理 QP = {CURRENT_QP} (模式: {SECTION}) ==========")
    
    if os.path.exists(BASELINE_RECON_YUV):
        print(f"\n[正在计算 Baseline 方案...]")
        avg_psnr_base, avg_ssim_base = calculate_roi_metrics(ORIGINAL_YUV, BASELINE_RECON_YUV, LABEL_DIR, WIDTH, HEIGHT, FRAMES_TO_TEST)
        if avg_psnr_base > 0:
            write_to_excel(EXCEL_FILE, CURRENT_QP, 'Baseline', avg_psnr_base, avg_ssim_base, SECTION)
    else:
        print(f"[警告] 找不到 Baseline 重建文件: {BASELINE_RECON_YUV}")
        
    if os.path.exists(ROI_RECON_YUV):
        print(f"\n[正在计算 ROI 方案...]")
        avg_psnr_roi, avg_ssim_roi = calculate_roi_metrics(ORIGINAL_YUV, ROI_RECON_YUV, LABEL_DIR, WIDTH, HEIGHT, FRAMES_TO_TEST)
        if avg_psnr_roi > 0:
            write_to_excel(EXCEL_FILE, CURRENT_QP, 'ROI', avg_psnr_roi, avg_ssim_roi, SECTION)
    else:
        print(f"[警告] 找不到 ROI 重建文件: {ROI_RECON_YUV}")
        
    print(f"\n========== QP = {CURRENT_QP} 处理完毕 ==========\n")