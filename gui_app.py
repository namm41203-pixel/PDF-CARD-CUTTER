import sys
import os
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
import fitz  # PyMuPDF

# Fix Windows console UTF-8 output
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from pdf_card_processor import (
    PDFCardProcessor,
    PAPER_SIZES_MM,
    COLOR_MAP,
    mm_to_pt,
    pt_to_mm,
    parse_card_range_str,
    parse_color,
)


CROP_STYLE_OPTIONS = [
    ("corner", "Dấu vạch cắt góc lề (Prepress Corner Marks - Chuẩn xén)"),
    ("card_corner", "Dấu cắt góc L ở 4 góc từng thẻ (Per-Card L-Corners)"),
    ("outline", "Viền khung xung quanh từng thẻ (Card Outlines)"),
    ("outer_box", "Viền khung bao ngoài khối thẻ (Outer Boundary Box)"),
    ("grid", "Đường kẻ lưới chia ô toàn trang (Full Page Grid)"),
    ("combined", "Kết hợp dấu góc lề + viền khung từng thẻ"),
    ("none", "Không kẻ viền (Blank)"),
]

ROTATE_MODE_OPTIONS = [
    ("none", "Không xoay (Giữ nguyên 0°)"),
    ("all", "Xoay 180° cho tất cả các thẻ"),
    ("alt_odd", "Xoay 180° xen kẽ các thẻ vị trí lẻ (Thẻ 1, 3, 5, 7...)"),
    ("alt_even", "Xoay 180° xen kẽ các thẻ vị trí chẵn (Thẻ 2, 4, 6, 8...)"),
    ("alt_rows", "Xoay 180° cho các hàng vị trí chẵn (Hàng 2, 4...)"),
    ("alt_cols", "Xoay 180° cho các cột vị trí chẵn (Cột 2, 4...)"),
    ("custom", "Tùy chọn danh sách thẻ cần xoay (Ví dụ: 1, 3, 5-8)"),
]


class PDFCardApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Công Cụ Dàn Trang PDF Thẻ & Tạo Viền Cắt Tay (PDF Card Imposition Tool)")
        self.geometry("1080x740")
        self.minsize(980, 650)

        # Apply clean theme
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")

        # Core state variables
        self.input_path = tk.StringVar(value="1.pdf" if os.path.exists("1.pdf") else "")
        self.output_path = tk.StringVar(value="2_da_tao_vien.pdf")
        self.paper_size = tk.StringVar(value="A4")
        self.orientation = tk.StringVar(value="portrait")
        self.rows = tk.IntVar(value=5)
        self.cols = tk.IntVar(value=2)
        self.card_w_mm = tk.StringVar(value="85.0")
        self.card_h_mm = tk.StringVar(value="54.0")
        self.gap_x_mm = tk.StringVar(value="0.0")
        self.gap_y_mm = tk.StringVar(value="0.0")
        self.crop_style = tk.StringVar(value="corner")
        self.crop_len_mm = tk.StringVar(value="5.0")
        self.crop_offset_mm = tk.StringVar(value="0.0")
        self.line_width_pt = tk.StringVar(value="0.5")
        self.line_color = tk.StringVar(value="black")  # Can be color name or Hex (#FF0000)
        self.line_style = tk.StringVar(value="solid")
        self.duplex_mode = tk.BooleanVar(value=False)
        self.repeat_count = tk.IntVar(value=1)
        
        # 180-degree rotation state variables
        self.rotate_mode_label_var = tk.StringVar(value=ROTATE_MODE_OPTIONS[0][1])
        self.custom_rotate_cards_str = tk.StringVar(value="")

        self._create_widgets()
        self._auto_detect_card_size()
        self._update_preview()

    def _create_widgets(self):
        # Top Banner
        header = ttk.Frame(self, padding=10)
        header.pack(fill=tk.X)
        lbl_title = ttk.Label(
            header,
            text="✂️ CÔNG CỤ TẠO VIỀN CẮT & DÀN TRANG PDF THẺ / DANH THIẾP",
            font=("Segoe UI", 14, "bold"),
            foreground="#1E3A8A"
        )
        lbl_title.pack(side=tk.LEFT)

        main_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Left Column: Settings Panel
        left_frame = ttk.Frame(main_pane, padding=5)
        main_pane.add(left_frame, weight=1)

        # Right Column: Visual Preview Panel
        right_frame = ttk.LabelFrame(main_pane, text=" 👁️ Xem Trước Bố Cục Trang (Live Preview) ", padding=10)
        main_pane.add(right_frame, weight=1)

        # --- File Selection Frame ---
        f_file = ttk.LabelFrame(left_frame, text=" 📁 Chọn File PDF ", padding=8)
        f_file.pack(fill=tk.X, pady=4)

        ttk.Label(f_file, text="File gốc (chưa xử lý):").grid(row=0, column=0, sticky=tk.W, pady=2)
        e_in = ttk.Entry(f_file, textvariable=self.input_path, width=32)
        e_in.grid(row=0, column=1, sticky=tk.EW, padx=4, pady=2)
        ttk.Button(f_file, text="Chọn...", command=self._browse_input).grid(row=0, column=2, pady=2)

        ttk.Label(f_file, text="File lưu (có viền cắt):").grid(row=1, column=0, sticky=tk.W, pady=2)
        e_out = ttk.Entry(f_file, textvariable=self.output_path, width=32)
        e_out.grid(row=1, column=1, sticky=tk.EW, padx=4, pady=2)
        ttk.Button(f_file, text="Chọn...", command=self._browse_output).grid(row=1, column=2, pady=2)

        f_file.columnconfigure(1, weight=1)

        # --- Settings Notebook / Tabs ---
        notebook = ttk.Notebook(left_frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=4)

        # Tab 1: Layout & Paper
        tab_layout = ttk.Frame(notebook, padding=8)
        notebook.add(tab_layout, text=" Khổ Giấy & Bố Cục ")

        ttk.Label(tab_layout, text="Khổ giấy in:").grid(row=0, column=0, sticky=tk.W, pady=4)
        c_paper = ttk.Combobox(tab_layout, textvariable=self.paper_size, values=list(PAPER_SIZES_MM.keys()), state="readonly", width=12)
        c_paper.grid(row=0, column=1, sticky=tk.W, pady=4)
        c_paper.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Hướng giấy:").grid(row=0, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        f_orient = ttk.Frame(tab_layout)
        f_orient.grid(row=0, column=3, sticky=tk.W, pady=4)
        rb_p = ttk.Radiobutton(f_orient, text="Dọc", value="portrait", variable=self.orientation, command=self._on_setting_changed)
        rb_l = ttk.Radiobutton(f_orient, text="Ngang", value="landscape", variable=self.orientation, command=self._on_setting_changed)
        rb_p.pack(side=tk.LEFT)
        rb_l.pack(side=tk.LEFT, padx=5)

        ttk.Label(tab_layout, text="Số hàng (Rows):").grid(row=1, column=0, sticky=tk.W, pady=4)
        sp_rows = ttk.Spinbox(tab_layout, from_=1, to=20, textvariable=self.rows, width=10, command=self._on_setting_changed)
        sp_rows.grid(row=1, column=1, sticky=tk.W, pady=4)
        sp_rows.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Số cột (Cols):").grid(row=1, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        sp_cols = ttk.Spinbox(tab_layout, from_=1, to=10, textvariable=self.cols, width=10, command=self._on_setting_changed)
        sp_cols.grid(row=1, column=3, sticky=tk.W, pady=4)
        sp_cols.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Rộng thẻ (mm):").grid(row=2, column=0, sticky=tk.W, pady=4)
        e_cw = ttk.Entry(tab_layout, textvariable=self.card_w_mm, width=12)
        e_cw.grid(row=2, column=1, sticky=tk.W, pady=4)
        e_cw.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Cao thẻ (mm):").grid(row=2, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        e_ch = ttk.Entry(tab_layout, textvariable=self.card_h_mm, width=12)
        e_ch.grid(row=2, column=3, sticky=tk.W, pady=4)
        e_ch.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Khoảng cách X (Gap mm):").grid(row=3, column=0, sticky=tk.W, pady=4)
        e_gx = ttk.Entry(tab_layout, textvariable=self.gap_x_mm, width=12)
        e_gx.grid(row=3, column=1, sticky=tk.W, pady=4)
        e_gx.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_layout, text="Khoảng cách Y (Gap mm):").grid(row=3, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        e_gy = ttk.Entry(tab_layout, textvariable=self.gap_y_mm, width=12)
        e_gy.grid(row=3, column=3, sticky=tk.W, pady=4)
        e_gy.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        # Tab 2: Crop Marks & Color Settings
        tab_crop = ttk.Frame(notebook, padding=8)
        notebook.add(tab_crop, text=" Viền Cắt & Màu Nét ")

        ttk.Label(tab_crop, text="Kiểu viền/dấu cắt:").grid(row=0, column=0, sticky=tk.W, pady=4)
        
        self.crop_style_combo_labels = [opt[1] for opt in CROP_STYLE_OPTIONS]
        self.crop_style_label_var = tk.StringVar(value=CROP_STYLE_OPTIONS[0][1])

        c_style = ttk.Combobox(
            tab_crop,
            textvariable=self.crop_style_label_var,
            values=self.crop_style_combo_labels,
            width=36,
            state="readonly"
        )
        c_style.grid(row=0, column=1, columnspan=3, sticky=tk.W, pady=4)
        c_style.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())

        ttk.Label(tab_crop, text="Chiều dài dấu cắt (mm):").grid(row=1, column=0, sticky=tk.W, pady=4)
        e_cl = ttk.Entry(tab_crop, textvariable=self.crop_len_mm, width=10)
        e_cl.grid(row=1, column=1, sticky=tk.W, pady=4)
        e_cl.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_crop, text="Khoảng lùi offset (mm):").grid(row=1, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        e_co = ttk.Entry(tab_crop, textvariable=self.crop_offset_mm, width=10)
        e_co.grid(row=1, column=3, sticky=tk.W, pady=4)
        e_co.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_crop, text="Độ dày nét kẻ (pt):").grid(row=2, column=0, sticky=tk.W, pady=4)
        c_lw = ttk.Combobox(tab_crop, textvariable=self.line_width_pt, values=["0.25", "0.5", "0.75", "1.0", "1.5", "2.0"], width=10)
        c_lw.grid(row=2, column=1, sticky=tk.W, pady=4)
        c_lw.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())
        c_lw.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        ttk.Label(tab_crop, text="Kiểu nét:").grid(row=2, column=2, sticky=tk.W, padx=(10, 0), pady=4)
        c_ls = ttk.Combobox(tab_crop, textvariable=self.line_style, values=["solid", "dashed", "dotted"], width=10, state="readonly")
        c_ls.grid(row=2, column=3, sticky=tk.W, pady=4)
        c_ls.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())

        # COLOR PICKER SECTION
        ttk.Label(tab_crop, text="Màu viền cắt:").grid(row=3, column=0, sticky=tk.W, pady=6)
        
        f_color = ttk.Frame(tab_crop)
        f_color.grid(row=3, column=1, columnspan=3, sticky=tk.W, pady=6)

        c_col = ttk.Combobox(f_color, textvariable=self.line_color, values=list(COLOR_MAP.keys()), width=12)
        c_col.pack(side=tk.LEFT)
        c_col.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())
        c_col.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        # Color indicator preview box
        self.color_preview_box = tk.Label(f_color, text="    ", bg="black", relief=tk.SOLID, bd=1)
        self.color_preview_box.pack(side=tk.LEFT, padx=6)

        # Color picker button
        btn_pick_color = ttk.Button(f_color, text="🎨 Bảng Màu...", command=self._pick_custom_color)
        btn_pick_color.pack(side=tk.LEFT, padx=2)

        # Tab 3: Rotate 180 & Advanced
        tab_rot = ttk.Frame(notebook, padding=8)
        notebook.add(tab_rot, text=" 🔄 Xoay 180° Tùy Thẻ ")

        ttk.Label(tab_rot, text="Chế độ xoay 180°:").grid(row=0, column=0, sticky=tk.W, pady=6)
        
        self.rot_mode_combo_labels = [opt[1] for opt in ROTATE_MODE_OPTIONS]

        c_rot = ttk.Combobox(
            tab_rot,
            textvariable=self.rotate_mode_label_var,
            values=self.rot_mode_combo_labels,
            width=36,
            state="readonly"
        )
        c_rot.grid(row=0, column=1, columnspan=3, sticky=tk.W, pady=6)
        c_rot.bind("<<ComboboxSelected>>", lambda e: self._on_setting_changed())

        ttk.Label(tab_rot, text="Danh sách thẻ xoay 180°:").grid(row=1, column=0, sticky=tk.W, pady=6)
        e_rot_list = ttk.Entry(tab_rot, textvariable=self.custom_rotate_cards_str, width=36)
        e_rot_list.grid(row=1, column=1, columnspan=3, sticky=tk.W, pady=6)
        e_rot_list.bind("<KeyRelease>", lambda e: self._on_setting_changed())
        ttk.Label(tab_rot, text="*(Nhập số thứ tự thẻ, vd: 1, 3, 5-8 để xoay thẻ chỉ định)*", font=("Segoe UI", 8, "italic"), foreground="#6B7280").grid(row=2, column=1, columnspan=3, sticky=tk.W)

        # Tab 4: Print Options
        tab_print = ttk.Frame(notebook, padding=8)
        notebook.add(tab_print, text=" In 2 Mặt & Nhân Bản ")

        chk_dup = ttk.Checkbutton(
            tab_print,
            text="🔄 Kích hoạt chế độ lật cột ở trang chẵn (Dành cho in đảo 2 mặt)",
            variable=self.duplex_mode,
            command=self._on_setting_changed
        )
        chk_dup.pack(anchor=tk.W, pady=6)

        f_rep = ttk.Frame(tab_print)
        f_rep.pack(anchor=tk.W, pady=6)
        ttk.Label(f_rep, text="Số bản nhân bản cho mỗi mẫu thẻ:").pack(side=tk.LEFT)
        sp_rep = ttk.Spinbox(f_rep, from_=1, to=100, textvariable=self.repeat_count, width=8, command=self._on_setting_changed)
        sp_rep.pack(side=tk.LEFT, padx=6)
        sp_rep.bind("<KeyRelease>", lambda e: self._on_setting_changed())

        # Action Buttons Area
        f_actions = ttk.Frame(left_frame, padding=5)
        f_actions.pack(fill=tk.X, pady=6)

        btn_run = tk.Button(
            f_actions,
            text="⚡ TIẾN HÀNH XỬ LÝ & XUẤT FILE PDF",
            font=("Segoe UI", 11, "bold"),
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            activeforeground="white",
            relief=tk.RAISED,
            bd=2,
            pady=8,
            command=self._run_processing
        )
        btn_run.pack(fill=tk.X, pady=4)

        f_sub_btn = ttk.Frame(f_actions)
        f_sub_btn.pack(fill=tk.X)
        btn_folder = ttk.Button(f_sub_btn, text="📁 Mở Thư Mục Chứa File", command=self._open_output_dir)
        btn_folder.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Right Frame: Canvas Preview & Summary Label
        self.lbl_summary = ttk.Label(right_frame, text="Thông tin bố cục: ...", font=("Segoe UI", 9, "bold"), foreground="#1F2937")
        self.lbl_summary.pack(anchor=tk.W, pady=(0, 6))

        self.canvas = tk.Canvas(right_frame, bg="#E5E7EB", highlightthickness=1, highlightbackground="#D1D5DB")
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def _pick_custom_color(self):
        curr = self.line_color.get()
        # Open color chooser dialog
        rgb, hex_code = colorchooser.askcolor(initialcolor=curr, title="Chọn màu viền cắt")
        if hex_code:
            self.line_color.set(hex_code)
            self._on_setting_changed()

    def _get_clean_crop_style(self) -> str:
        label = self.crop_style_label_var.get()
        for key, desc in CROP_STYLE_OPTIONS:
            if desc == label:
                return key
        return "corner"

    def _get_clean_rotate_mode(self) -> str:
        label = self.rotate_mode_label_var.get()
        for key, desc in ROTATE_MODE_OPTIONS:
            if desc == label:
                return key
        return "none"

    def _browse_input(self):
        filename = filedialog.askopenfilename(
            title="Chọn file PDF gốc",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if filename:
            self.input_path.set(filename)
            self._auto_detect_card_size()
            self._update_preview()

    def _browse_output(self):
        filename = filedialog.asksaveasfilename(
            title="Chọn vị trí lưu file PDF kết quả",
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if filename:
            self.output_path.set(filename)

    def _auto_detect_card_size(self):
        path = self.input_path.get()
        if path and os.path.exists(path):
            try:
                proc = PDFCardProcessor(path)
                self.card_w_mm.set(f"{proc.default_card_w_mm:.1f}")
                self.card_h_mm.set(f"{proc.default_card_h_mm:.1f}")
            except Exception:
                pass

    def _on_setting_changed(self):
        self._update_preview()

    def _update_preview(self):
        self.canvas.delete("all")
        cv_w = self.canvas.winfo_width()
        cv_h = self.canvas.winfo_height()
        if cv_w < 50 or cv_h < 50:
            self.after(100, self._update_preview)
            return

        # Parse line color & update color indicator box
        c_val = self.line_color.get()
        r_f, g_f, b_f = parse_color(c_val)
        hex_color = f"#{int(r_f*255):02x}{int(g_f*255):02x}{int(b_f*255):02x}"
        try:
            self.color_preview_box.config(bg=hex_color)
        except Exception:
            pass

        # Fetch paper size
        paper_name = self.paper_size.get()
        pw_mm, ph_mm = PAPER_SIZES_MM.get(paper_name.upper(), (210.0, 297.0))
        if self.orientation.get() == "landscape":
            if pw_mm < ph_mm:
                pw_mm, ph_mm = ph_mm, pw_mm
        else:
            if pw_mm > ph_mm:
                pw_mm, ph_mm = ph_mm, pw_mm

        # Parse grid settings
        try:
            rows = max(1, self.rows.get())
            cols = max(1, self.cols.get())
            cw_mm = max(1.0, float(self.card_w_mm.get()))
            ch_mm = max(1.0, float(self.card_h_mm.get()))
            gx_mm = max(0.0, float(self.gap_x_mm.get()))
            gy_mm = max(0.0, float(self.gap_y_mm.get()))
            crop_style_val = self._get_clean_crop_style()
            rot_mode = self._get_clean_rotate_mode()
            custom_rot_set = parse_card_range_str(self.custom_rotate_cards_str.get())
        except ValueError:
            return

        grid_w_mm = cols * cw_mm + (cols - 1) * gx_mm
        grid_h_mm = rows * ch_mm + (rows - 1) * gy_mm

        m_left_mm = (pw_mm - grid_w_mm) / 2.0
        m_top_mm = (ph_mm - grid_h_mm) / 2.0

        # Update summary text
        sum_txt = f"Khổ giấy: {paper_name} ({pw_mm:.0f}x{ph_mm:.0f}mm) | {cols}x{rows} = {cols*rows} thẻ/trang | Màu viền: {c_val}"
        self.lbl_summary.config(text=sum_txt)

        # Scale paper onto canvas with padding
        pad = 20
        avail_w = cv_w - 2 * pad
        avail_h = cv_h - 2 * pad

        scale = min(avail_w / pw_mm, avail_h / ph_mm)

        paper_draw_w = pw_mm * scale
        paper_draw_h = ph_mm * scale

        px0 = (cv_w - paper_draw_w) / 2.0
        py0 = (cv_h - paper_draw_h) / 2.0
        px1 = px0 + paper_draw_w
        py1 = py0 + paper_draw_h

        # Draw sheet shadow & background
        self.canvas.create_rectangle(px0 + 4, py0 + 4, px1 + 4, py1 + 4, fill="#9CA3AF", outline="")
        self.canvas.create_rectangle(px0, py0, px1, py1, fill="white", outline="#4B5563", width=1)

        # Draw cards
        card_fill = "#DBEAFE"  # Light blue
        card_outline = hex_color if crop_style_val in ["outline", "combined", "outer_box"] else "#6B7280"

        for r in range(rows):
            for c in range(cols):
                cx0_mm = m_left_mm + c * (cw_mm + gx_mm)
                cy0_mm = m_top_mm + r * (ch_mm + gy_mm)
                cx1_mm = cx0_mm + cw_mm
                cy1_mm = cy0_mm + ch_mm

                cx0 = px0 + cx0_mm * scale
                cy0 = py0 + cy0_mm * scale
                cx1 = px0 + cx1_mm * scale
                cy1 = py0 + cy1_mm * scale

                card_idx = r * cols + c + 1
                
                # Check rotation status for preview
                is_rotated = False
                if rot_mode == "all":
                    is_rotated = True
                elif rot_mode == "alt_odd" and (card_idx % 2 == 1):
                    is_rotated = True
                elif rot_mode in ["alt_even", "alternating"] and (card_idx % 2 == 0):
                    is_rotated = True
                elif rot_mode == "alt_rows" and (r % 2 == 1):
                    is_rotated = True
                elif rot_mode == "alt_cols" and (c % 2 == 1):
                    is_rotated = True
                elif rot_mode == "custom" and (card_idx in custom_rot_set):
                    is_rotated = True

                bg_fill = "#FDE68A" if is_rotated else card_fill  # Yellowish highlight for rotated cards
                border_col = "#D97706" if is_rotated else card_outline

                self.canvas.create_rectangle(cx0, cy0, cx1, cy1, fill=bg_fill, outline=border_col, width=1)
                
                # Draw card index & rotation text tag
                label_str = f"Thẻ {card_idx}\n(🔄 180°)" if is_rotated else f"Thẻ {card_idx}"
                text_col = "#B45309" if is_rotated else "#1E40AF"
                self.canvas.create_text((cx0 + cx1) / 2, (cy0 + cy1) / 2, text=label_str, font=("Segoe UI", 8, "bold" if is_rotated else "normal"), fill=text_col, justify=tk.CENTER)

        # Draw crop mark indicators on canvas preview using hex_color
        crop_color = hex_color
        if crop_style_val in ["corner", "combined"]:
            x_coords_mm = []
            for c in range(cols):
                x0 = m_left_mm + c * (cw_mm + gx_mm)
                x_coords_mm.extend([x0, x0 + cw_mm])

            y_coords_mm = []
            for r in range(rows):
                y0 = m_top_mm + r * (ch_mm + gy_mm)
                y_coords_mm.extend([y0, y0 + ch_mm])

            x_coords_mm = sorted(list(set([round(x, 1) for x in x_coords_mm])))
            y_coords_mm = sorted(list(set([round(y, 1) for y in y_coords_mm])))

            g_left = px0 + x_coords_mm[0] * scale
            g_right = px0 + x_coords_mm[-1] * scale
            g_top = py0 + y_coords_mm[0] * scale
            g_bottom = py0 + y_coords_mm[-1] * scale

            tick_len = 12  # canvas pixels

            for x_mm in x_coords_mm:
                cx = px0 + x_mm * scale
                self.canvas.create_line(cx, g_top, cx, g_top - tick_len, fill=crop_color, width=2)
                self.canvas.create_line(cx, g_bottom, cx, g_bottom + tick_len, fill=crop_color, width=2)

            for y_mm in y_coords_mm:
                cy = py0 + y_mm * scale
                self.canvas.create_line(g_left, cy, g_left - tick_len, cy, fill=crop_color, width=2)
                self.canvas.create_line(g_right, cy, g_right + tick_len, cy, fill=crop_color, width=2)

        elif crop_style_val == "card_corner":
            tick_len = 8
            for r in range(rows):
                for c in range(cols):
                    cx0_mm = m_left_mm + c * (cw_mm + gx_mm)
                    cy0_mm = m_top_mm + r * (ch_mm + gy_mm)
                    cx1_mm = cx0_mm + cw_mm
                    cy1_mm = cy0_mm + ch_mm

                    cx0 = px0 + cx0_mm * scale
                    cy0 = py0 + cy0_mm * scale
                    cx1 = px0 + cx1_mm * scale
                    cy1 = py0 + cy1_mm * scale

                    # Top-left L
                    self.canvas.create_line(cx0 - tick_len, cy0, cx0, cy0, fill=crop_color, width=2)
                    self.canvas.create_line(cx0, cy0 - tick_len, cx0, cy0, fill=crop_color, width=2)
                    # Top-right L
                    self.canvas.create_line(cx1 + tick_len, cy0, cx1, cy0, fill=crop_color, width=2)
                    self.canvas.create_line(cx1, cy0 - tick_len, cx1, cy0, fill=crop_color, width=2)
                    # Bottom-left L
                    self.canvas.create_line(cx0 - tick_len, cy1, cx0, cy1, fill=crop_color, width=2)
                    self.canvas.create_line(cx0, cy1 + tick_len, cx0, cy1, fill=crop_color, width=2)
                    # Bottom-right L
                    self.canvas.create_line(cx1 + tick_len, cy1, cx1, cy1, fill=crop_color, width=2)
                    self.canvas.create_line(cx1, cy1 + tick_len, cx1, cy1, fill=crop_color, width=2)

        elif crop_style_val == "outer_box":
            g_left = px0 + m_left_mm * scale
            g_top = py0 + m_top_mm * scale
            g_right = g_left + grid_w_mm * scale
            g_bottom = g_top + grid_h_mm * scale
            self.canvas.create_rectangle(g_left, g_top, g_right, g_bottom, outline=crop_color, width=2)

        elif crop_style_val == "grid":
            x_coords_mm = []
            for c in range(cols):
                x0 = m_left_mm + c * (cw_mm + gx_mm)
                x_coords_mm.extend([x0, x0 + cw_mm])

            y_coords_mm = []
            for r in range(rows):
                y0 = m_top_mm + r * (ch_mm + gy_mm)
                y_coords_mm.extend([y0, y0 + ch_mm])

            x_coords_mm = sorted(list(set([round(x, 1) for x in x_coords_mm])))
            y_coords_mm = sorted(list(set([round(y, 1) for y in y_coords_mm])))

            for x_mm in x_coords_mm:
                cx = px0 + x_mm * scale
                self.canvas.create_line(cx, py0, cx, py1, fill=crop_color, dash=(3, 3), width=1)

            for y_mm in y_coords_mm:
                cy = py0 + y_mm * scale
                self.canvas.create_line(px0, cy, px1, cy, fill=crop_color, dash=(3, 3), width=1)

    def _run_processing(self):
        in_file = self.input_path.get().strip()
        out_file = self.output_path.get().strip()

        if not in_file or not os.path.exists(in_file):
            messagebox.showerror("Lỗi", "Vui lòng chọn file PDF gốc hợp lệ!")
            return

        if not out_file:
            messagebox.showerror("Lỗi", "Vui lòng chỉ định đường dẫn lưu file đầu ra!")
            return

        crop_style_val = self._get_clean_crop_style()
        rot_mode = self._get_clean_rotate_mode()

        try:
            processor = PDFCardProcessor(in_file)
            res = processor.process(
                output_pdf_path=out_file,
                paper_size=self.paper_size.get(),
                orientation=self.orientation.get(),
                rows=self.rows.get(),
                cols=self.cols.get(),
                card_w_mm=float(self.card_w_mm.get()),
                card_h_mm=float(self.card_h_mm.get()),
                gap_x_mm=float(self.gap_x_mm.get()),
                gap_y_mm=float(self.gap_y_mm.get()),
                crop_mark_style=crop_style_val,
                crop_mark_len_mm=float(self.crop_len_mm.get()),
                crop_mark_offset_mm=float(self.crop_offset_mm.get()),
                line_width_pt=float(self.line_width_pt.get()),
                line_color_name=self.line_color.get(),
                line_style=self.line_style.get(),
                duplex_mode=self.duplex_mode.get(),
                repeat_count=self.repeat_count.get(),
                rotate_mode=rot_mode,
                custom_rotate_cards_str=self.custom_rotate_cards_str.get()
            )

            msg = (
                f"✅ ĐÃ TẠO FILE PDF THÀNH CÔNG!\n\n"
                f"• Đường dẫn: {res['output_pdf_path']}\n"
                f"• Tổng số tờ/trang A4: {res['total_sheets']} trang\n"
                f"• Tổng số thẻ đã ghép: {res['total_cards']} thẻ\n"
                f"• Bố cục: {res['grid'][1]} cột x {res['grid'][0]} hàng\n"
                f"• Màu viền cắt: {self.line_color.get()}\n\n"
                f"Bạn có muốn mở thư mục chứa file ngay không?"
            )
            if messagebox.askyesno("Thành công", msg):
                self._open_output_dir()

        except Exception as ex:
            messagebox.showerror("Lỗi khi xử lý", f"Đã xảy ra lỗi:\n{str(ex)}")

    def _open_output_dir(self):
        out_file = self.output_path.get().strip()
        folder = os.path.dirname(os.path.abspath(out_file)) if out_file else os.getcwd()
        if os.path.exists(folder):
            if sys.platform == "win32":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.run(["open", folder])
            else:
                subprocess.run(["xdg-open", folder])


def main():
    app = PDFCardApp()
    app.mainloop()


if __name__ == "__main__":
    main()
