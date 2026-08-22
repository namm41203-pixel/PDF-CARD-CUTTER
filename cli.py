import argparse
import sys
import os

# Fix Windows console UTF-8 output
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from pdf_card_processor import PDFCardProcessor, PAPER_SIZES_MM, COLOR_MAP

def main():
    parser = argparse.ArgumentParser(
        description="Công cụ dàn trang PDF thẻ/danh thiếp & tạo viền cắt cho cắt tay (PDF Card Imposition Tool)"
    )
    parser.add_argument("-i", "--input", default="1.pdf", help="Đường dẫn file PDF đầu vào (mặc định: 1.pdf)")
    parser.add_argument("-o", "--output", default="2_with_borders.pdf", help="Đường dẫn file PDF đầu ra (mặc định: 2_with_borders.pdf)")
    parser.add_argument("-p", "--paper", default="A4", choices=list(PAPER_SIZES_MM.keys()) + ["Custom"], help="Khổ giấy (A4, A3, Letter, Legal, Custom)")
    parser.add_argument("--custom-paper", nargs=2, type=float, metavar=("W_MM", "H_MM"), help="Kích thước khổ giấy tùy chỉnh tính bằng mm (rộng cao)")
    parser.add_argument("--orientation", default="portrait", choices=["portrait", "landscape"], help="Hướng giấy: portrait (dọc) hoặc landscape (ngang)")
    parser.add_argument("-r", "--rows", type=int, default=5, help="Số hàng thẻ trên 1 trang (mặc định: 5)")
    parser.add_argument("-c", "--cols", type=int, default=2, help="Số cột thẻ trên 1 trang (mặc định: 2)")
    parser.add_argument("--card-width", type=float, help="Chiều rộng thẻ (mm). Mặc định tự động đo từ file PDF")
    parser.add_argument("--card-height", type=float, help="Chiều cao thẻ (mm). Mặc định tự động đo từ file PDF")
    parser.add_argument("--gap-x", type=float, default=0.0, help="Khoảng cách ngang giữa các thẻ (mm, mặc định: 0)")
    parser.add_argument("--gap-y", type=float, default=0.0, help="Khoảng cách dọc giữa các thẻ (mm, mặc định: 0)")
    parser.add_argument("--margin-left", type=float, help="Lề trái (mm). Mặc định tự động căn giữa")
    parser.add_argument("--margin-top", type=float, help="Lề trên (mm). Mặc định tự động căn giữa")
    
    parser.add_argument(
        "--crop-style",
        default="corner",
        choices=["corner", "card_corner", "outline", "outer_box", "grid", "combined", "none"],
        help="Kiểu viền/dấu cắt: corner (dấu lề), card_corner (dấu góc từng thẻ), outline (khung thẻ), outer_box (khung bao toàn khối), grid (lưới toàn trang), combined (kết hợp), none (không kẻ)"
    )
    parser.add_argument("--crop-len", type=float, default=5.0, help="Độ dài vạch cắt góc (mm, mặc định: 5.0)")
    parser.add_argument("--crop-offset", type=float, default=0.0, help="Khoảng lùi vạch cắt ra khỏi mép thẻ (mm, mặc định: 0.0)")
    parser.add_argument("--line-width", type=float, default=0.5, help="Độ dày nét kẻ (pt, mặc định: 0.5)")
    parser.add_argument("--line-color", default="black", choices=list(COLOR_MAP.keys()), help="Màu nét kẻ (black, dark_gray, light_gray, red, blue, cyan)")
    parser.add_argument("--line-style", default="solid", choices=["solid", "dashed", "dotted"], help="Kiểu nét kẻ: solid (liền), dashed (đứt), dotted (chấm)")
    
    parser.add_argument("--duplex", action="store_true", help="Kích hoạt chế độ lật cột ở trang chẵn phục vụ in 2 mặt")
    parser.add_argument("--repeat", type=int, default=1, help="Số lần lặp lại cho mỗi mẫu thẻ (mặc định: 1)")
    parser.add_argument("--range", nargs=2, type=int, metavar=("START", "END"), help="Dải trang cần lấy từ file gốc (ví dụ: 1 10)")
    
    parser.add_argument("--rotate-mode", default="none", choices=["none", "all", "alt_odd", "alternating", "alt_even", "alt_rows", "alt_cols", "custom"], help="Chế độ xoay 180 độ: none (không xoay), all (xoay tất cả), alt_odd (xoay thẻ lẻ 1,3,5..), alternating/alt_even (xoay thẻ chẵn 2,4,6..), alt_rows (xoay hàng chẵn), alt_cols (xoay cột chẵn), custom (theo danh sách)")
    parser.add_argument("--rotate-cards", default="", help="Danh sách số thứ tự thẻ cần xoay 180 độ khi rotate-mode=custom (ví dụ: '1, 3, 5-8')")

    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Lỗi: Không tìm thấy file đầu vào '{args.input}'!")
        sys.exit(1)

    print(f"== Bắt đầu xử lý PDF ==")
    print(f"File đầu vào: {args.input}")
    print(f"Khổ giấy: {args.paper} ({args.orientation}) | Bố cục: {args.rows} hàng x {args.cols} cột")
    print(f"Kiểu viền cắt: {args.crop_style} | Nét kẻ: {args.line_style}, màu {args.line_color}, dày {args.line_width}pt")
    if args.rotate_mode != "none":
        print(f"Chế độ xoay 180°: {args.rotate_mode} {f'({args.rotate_cards})' if args.rotate_cards else ''}")

    custom_paper_tuple = tuple(args.custom_paper) if args.custom_paper else None
    page_range_tuple = tuple(args.range) if args.range else None

    processor = PDFCardProcessor(args.input)
    res = processor.process(
        output_pdf_path=args.output,
        paper_size=args.paper,
        custom_paper_mm=custom_paper_tuple,
        orientation=args.orientation,
        rows=args.rows,
        cols=args.cols,
        card_w_mm=args.card_width,
        card_h_mm=args.card_height,
        gap_x_mm=args.gap_x,
        gap_y_mm=args.gap_y,
        margin_left_mm=args.margin_left,
        margin_top_mm=args.margin_top,
        crop_mark_style=args.crop_style,
        crop_mark_len_mm=args.crop_len,
        crop_mark_offset_mm=args.crop_offset,
        line_width_pt=args.line_width,
        line_color_name=args.line_color,
        line_style=args.line_style,
        duplex_mode=args.duplex,
        repeat_count=args.repeat,
        page_range=page_range_tuple,
        rotate_mode=args.rotate_mode,
        custom_rotate_cards_str=args.rotate_cards,
    )

    print(f"\n=> Xử lý thành công! File đầu ra: '{res['output_pdf_path']}'")
    print(f"Tổng số trang A4/tờ in: {res['total_sheets']} trang")
    print(f"Tổng số thẻ đã xếp: {res['total_cards']} thẻ")
    print(f"Kích thước thẻ: {res['card_size_mm'][0]:.1f}mm x {res['card_size_mm'][1]:.1f}mm")
    print(f"Căn lề: Trái {res['margin_left_mm']:.1f}mm, Trên {res['margin_top_mm']:.1f}mm")

if __name__ == "__main__":
    main()
