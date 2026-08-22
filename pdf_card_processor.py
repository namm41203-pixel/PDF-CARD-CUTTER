import fitz  # PyMuPDF
import math
from typing import Tuple, Dict, Any, Optional, Set, List, Union


# Dimensions in mm for standard paper sizes (Width x Height in Portrait)
PAPER_SIZES_MM: Dict[str, Tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "A5": (148.0, 210.0),
}

# Color definitions (RGB floats 0.0 - 1.0)
COLOR_MAP: Dict[str, Tuple[float, float, float]] = {
    "black": (0.0, 0.0, 0.0),
    "dark_gray": (0.33, 0.33, 0.33),
    "light_gray": (0.7, 0.7, 0.7),
    "red": (1.0, 0.0, 0.0),
    "green": (0.0, 0.6, 0.0),
    "blue": (0.0, 0.0, 1.0),
    "cyan": (0.0, 0.8, 0.8),
    "magenta": (0.9, 0.0, 0.9),
    "yellow": (0.9, 0.8, 0.0),
    "orange": (1.0, 0.5, 0.0),
    "purple": (0.5, 0.0, 0.5),
    "white": (1.0, 1.0, 1.0),
}

MM_TO_PT = 72.0 / 25.4
PT_TO_MM = 25.4 / 72.0


def mm_to_pt(mm_val: float) -> float:
    return mm_val * MM_TO_PT


def pt_to_mm(pt_val: float) -> float:
    return pt_val * PT_TO_MM


def parse_color(color_val: Union[str, Tuple[float, float, float]]) -> Tuple[float, float, float]:
    """
    Parses color names ('black', 'red'), hex strings ('#FF5733'), or RGB tuples into (r, g, b) floats (0-1).
    """
    if isinstance(color_val, (tuple, list)) and len(color_val) == 3:
        if any(v > 1.0 for v in color_val):
            return (color_val[0] / 255.0, color_val[1] / 255.0, color_val[2] / 255.0)
        return (float(color_val[0]), float(color_val[1]), float(color_val[2]))

    if isinstance(color_val, str):
        c_str = color_val.strip().lower()
        if c_str in COLOR_MAP:
            return COLOR_MAP[c_str]
        if c_str.startswith("#"):
            c_hex = c_str.lstrip("#")
            if len(c_hex) == 6:
                try:
                    r = int(c_hex[0:2], 16) / 255.0
                    g = int(c_hex[2:4], 16) / 255.0
                    b = int(c_hex[4:6], 16) / 255.0
                    return (r, g, b)
                except ValueError:
                    pass

    return (0.0, 0.0, 0.0)


def parse_card_range_str(range_str: str) -> Set[int]:
    """
    Parses strings like '1, 3, 5-8, 10' into a set of 1-based card numbers {1, 3, 5, 6, 7, 8, 10}.
    """
    res = set()
    if not range_str or not range_str.strip():
        return res
    parts = range_str.replace(";", ",").split(",")
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if "-" in p:
            sub = p.split("-")
            if len(sub) == 2 and sub[0].isdigit() and sub[1].isdigit():
                start, end = int(sub[0]), int(sub[1])
                for idx in range(min(start, end), max(start, end) + 1):
                    res.add(idx)
        elif p.isdigit():
            res.add(int(p))
    return res


class PDFCardProcessor:
    """
    Engine to arrange cards from an input PDF onto sheets (e.g. A4)
    with customizable grid layout, crop marks, margins, duplex mirroring, spacing,
    180-degree rotation options, and custom line color support.
    """

    def __init__(self, input_pdf_path: str):
        self.input_pdf_path = input_pdf_path
        self.doc_in = fitz.open(input_pdf_path)
        self.total_input_pages = len(self.doc_in)
        
        # Get dimensions of the first card in mm
        if self.total_input_pages > 0:
            rect = self.doc_in[0].rect
            self.default_card_w_mm = pt_to_mm(rect.width)
            self.default_card_h_mm = pt_to_mm(rect.height)
        else:
            self.default_card_w_mm = 85.0
            self.default_card_h_mm = 54.0

    def process(
        self,
        output_pdf_path: str,
        paper_size: str = "A4",
        custom_paper_mm: Optional[Tuple[float, float]] = None,
        orientation: str = "portrait",  # 'portrait' or 'landscape'
        rows: int = 5,
        cols: int = 2,
        card_w_mm: Optional[float] = None,
        card_h_mm: Optional[float] = None,
        gap_x_mm: float = 0.0,
        gap_y_mm: float = 0.0,
        margin_left_mm: Optional[float] = None,  # None means auto-center
        margin_top_mm: Optional[float] = None,   # None means auto-center
        crop_mark_style: str = "corner",  # 'none', 'corner', 'card_corner', 'outline', 'outer_box', 'grid', 'combined'
        crop_mark_len_mm: float = 5.0,
        crop_mark_offset_mm: float = 0.0,
        line_width_pt: float = 0.5,
        line_color_name: Union[str, Tuple[float, float, float]] = "black",  # Hex string, color name, or RGB tuple
        line_style: str = "solid",  # 'solid', 'dashed', 'dotted'
        duplex_mode: bool = False,
        repeat_count: int = 1,
        page_range: Optional[Tuple[int, int]] = None,
        rotate_mode: str = "none",  # 'none', 'all', 'alt_odd', 'alt_even', 'alt_rows', 'alt_cols', 'custom'
        custom_rotate_cards_str: str = "",  # e.g. "1, 3, 5-8"
    ) -> Dict[str, Any]:
        """
        Process the PDF and save to output_pdf_path.
        Returns a summary dictionary of the layout execution.
        """
        # Parse sheet dimensions
        if custom_paper_mm and custom_paper_mm[0] > 0 and custom_paper_mm[1] > 0:
            pw_mm, ph_mm = custom_paper_mm
        else:
            pw_mm, ph_mm = PAPER_SIZES_MM.get(paper_size.upper(), (210.0, 297.0))

        if orientation.lower() == "landscape":
            if pw_mm < ph_mm:
                pw_mm, ph_mm = ph_mm, pw_mm
        else:
            if pw_mm > ph_mm:
                pw_mm, ph_mm = ph_mm, pw_mm

        page_w_pt = mm_to_pt(pw_mm)
        page_h_pt = mm_to_pt(ph_mm)

        # Parse card size
        cw_mm = card_w_mm if (card_w_mm and card_w_mm > 0) else self.default_card_w_mm
        ch_mm = card_h_mm if (card_h_mm and card_h_mm > 0) else self.default_card_h_mm
        card_w_pt = mm_to_pt(cw_mm)
        card_h_pt = mm_to_pt(ch_mm)

        gap_x_pt = mm_to_pt(gap_x_mm)
        gap_y_pt = mm_to_pt(gap_y_mm)

        # Total grid width & height
        grid_w_pt = cols * card_w_pt + (cols - 1) * gap_x_pt
        grid_h_pt = rows * card_h_pt + (rows - 1) * gap_y_pt

        # Calculate margins
        if margin_left_mm is not None:
            m_left_pt = mm_to_pt(margin_left_mm)
        else:
            m_left_pt = (page_w_pt - grid_w_pt) / 2.0

        if margin_top_mm is not None:
            m_top_pt = mm_to_pt(margin_top_mm)
        else:
            m_top_pt = (page_h_pt - grid_h_pt) / 2.0

        # Build list of input page indices considering page range & repeats
        start_idx = 0
        end_idx = self.total_input_pages
        if page_range:
            start_idx = max(0, page_range[0] - 1)
            end_idx = min(self.total_input_pages, page_range[1])

        input_page_indices = []
        for idx in range(start_idx, end_idx):
            for _ in range(repeat_count):
                input_page_indices.append(idx)

        total_cards_to_place = len(input_page_indices)
        cards_per_sheet = rows * cols
        total_sheets = math.ceil(total_cards_to_place / cards_per_sheet) if cards_per_sheet > 0 else 0

        # Parse custom rotation card set
        custom_rotate_set = parse_card_range_str(custom_rotate_cards_str)

        doc_out = fitz.open()

        card_counter = 0
        for sheet_idx in range(total_sheets):
            out_page = doc_out.new_page(width=page_w_pt, height=page_h_pt)
            is_back_page = (sheet_idx % 2 == 1) if duplex_mode else False

            # Slots on this sheet
            for r in range(rows):
                for c in range(cols):
                    if card_counter < total_cards_to_place:
                        in_page_idx = input_page_indices[card_counter]
                        card_num_1based = card_counter + 1

                        # Handle duplex column mirroring for even output pages (back side)
                        actual_col = (cols - 1 - c) if is_back_page else c

                        # Check 180-degree rotation condition
                        rot_angle = 0
                        if rotate_mode == "all":
                            rot_angle = 180
                        elif rotate_mode == "alt_odd" and (card_num_1based % 2 == 1):
                            rot_angle = 180
                        elif rotate_mode in ["alt_even", "alternating"] and (card_num_1based % 2 == 0):
                            rot_angle = 180
                        elif rotate_mode == "alt_rows" and (r % 2 == 1):
                            rot_angle = 180
                        elif rotate_mode == "alt_cols" and (actual_col % 2 == 1):
                            rot_angle = 180
                        elif rotate_mode == "custom" and (card_num_1based in custom_rotate_set):
                            rot_angle = 180

                        x0 = m_left_pt + actual_col * (card_w_pt + gap_x_pt)
                        y0 = m_top_pt + r * (card_h_pt + gap_y_pt)
                        x1 = x0 + card_w_pt
                        y1 = y0 + card_h_pt

                        rect = fitz.Rect(x0, y0, x1, y1)
                        out_page.show_pdf_page(rect, self.doc_in, in_page_idx, rotate=rot_angle)
                        card_counter += 1

            # Draw crop marks / borders
            self._draw_crop_marks(
                out_page=out_page,
                rows=rows,
                cols=cols,
                m_left_pt=m_left_pt,
                m_top_pt=m_top_pt,
                card_w_pt=card_w_pt,
                card_h_pt=card_h_pt,
                gap_x_pt=gap_x_pt,
                gap_y_pt=gap_y_pt,
                crop_mark_style=crop_mark_style,
                crop_mark_len_mm=crop_mark_len_mm,
                crop_mark_offset_mm=crop_mark_offset_mm,
                line_width_pt=line_width_pt,
                line_color_val=line_color_name,
                line_style=line_style,
                page_w_pt=page_w_pt,
                page_h_pt=page_h_pt,
            )

        doc_out.save(output_pdf_path)
        doc_out.close()

        return {
            "output_pdf_path": output_pdf_path,
            "total_sheets": total_sheets,
            "total_cards": total_cards_to_place,
            "paper_size_mm": (pw_mm, ph_mm),
            "card_size_mm": (cw_mm, ch_mm),
            "grid": (rows, cols),
            "margin_left_mm": pt_to_mm(m_left_pt),
            "margin_top_mm": pt_to_mm(m_top_pt),
        }

    def _draw_crop_marks(
        self,
        out_page: fitz.Page,
        rows: int,
        cols: int,
        m_left_pt: float,
        m_top_pt: float,
        card_w_pt: float,
        card_h_pt: float,
        gap_x_pt: float,
        gap_y_pt: float,
        crop_mark_style: str,
        crop_mark_len_mm: float,
        crop_mark_offset_mm: float,
        line_width_pt: float,
        line_color_val: Union[str, Tuple[float, float, float]],
        line_style: str,
        page_w_pt: float,
        page_h_pt: float,
    ):
        if crop_mark_style == "none":
            return

        color = parse_color(line_color_val)
        dashes = None
        if line_style == "dashed":
            dashes = "[3 3]"
        elif line_style == "dotted":
            dashes = "[1 2]"

        crop_len_pt = mm_to_pt(crop_mark_len_mm)
        crop_off_pt = mm_to_pt(crop_mark_offset_mm)

        # 1. Full rectangle outline around each card slot
        if crop_mark_style in ["outline", "combined"]:
            for r in range(rows):
                for c in range(cols):
                    x0 = m_left_pt + c * (card_w_pt + gap_x_pt)
                    y0 = m_top_pt + r * (card_h_pt + gap_y_pt)
                    rect = fitz.Rect(x0, y0, x0 + card_w_pt, y0 + card_h_pt)
                    out_page.draw_rect(
                        rect,
                        color=color,
                        width=line_width_pt,
                        dashes=dashes,
                        overlay=True,
                    )

        # 2. Outer grid boundary box
        if crop_mark_style in ["outer_box"]:
            grid_w_pt = cols * card_w_pt + (cols - 1) * gap_x_pt
            grid_h_pt = rows * card_h_pt + (rows - 1) * gap_y_pt
            outer_rect = fitz.Rect(m_left_pt, m_top_pt, m_left_pt + grid_w_pt, m_top_pt + grid_h_pt)
            out_page.draw_rect(
                outer_rect,
                color=color,
                width=line_width_pt,
                dashes=dashes,
                overlay=True,
            )

        # 3. Corner crop marks (Outside grid lines into paper margins)
        if crop_mark_style in ["corner", "combined"]:
            x_coords = []
            for c in range(cols):
                x0 = m_left_pt + c * (card_w_pt + gap_x_pt)
                x1 = x0 + card_w_pt
                x_coords.extend([x0, x1])

            y_coords = []
            for r in range(rows):
                y0 = m_top_pt + r * (card_h_pt + gap_y_pt)
                y1 = y0 + card_h_pt
                y_coords.extend([y0, y1])

            x_coords = sorted(list(set([round(x, 2) for x in x_coords])))
            y_coords = sorted(list(set([round(y, 2) for y in y_coords])))

            grid_top = y_coords[0]
            grid_bottom = y_coords[-1]
            grid_left = x_coords[0]
            grid_right = x_coords[-1]

            # Top & Bottom vertical tick marks along X boundaries
            for x in x_coords:
                p1 = fitz.Point(x, grid_top - crop_off_pt)
                p2 = fitz.Point(x, grid_top - crop_off_pt - crop_len_pt)
                out_page.draw_line(p1, p2, color=color, width=line_width_pt, dashes=dashes, overlay=True)

                p3 = fitz.Point(x, grid_bottom + crop_off_pt)
                p4 = fitz.Point(x, grid_bottom + crop_off_pt + crop_len_pt)
                out_page.draw_line(p3, p4, color=color, width=line_width_pt, dashes=dashes, overlay=True)

            # Left & Right horizontal tick marks along Y boundaries
            for y in y_coords:
                p1 = fitz.Point(grid_left - crop_off_pt, y)
                p2 = fitz.Point(grid_left - crop_off_pt - crop_len_pt, y)
                out_page.draw_line(p1, p2, color=color, width=line_width_pt, dashes=dashes, overlay=True)

                p3 = fitz.Point(grid_right + crop_off_pt, y)
                p4 = fitz.Point(grid_right + crop_off_pt + crop_len_pt, y)
                out_page.draw_line(p3, p4, color=color, width=line_width_pt, dashes=dashes, overlay=True)

        # 4. Per-card L-corner crop marks (Corner marks directly at 4 corners of every card)
        if crop_mark_style in ["card_corner"]:
            for r in range(rows):
                for c in range(cols):
                    cx0 = m_left_pt + c * (card_w_pt + gap_x_pt)
                    cy0 = m_top_pt + r * (card_h_pt + gap_y_pt)
                    cx1 = cx0 + card_w_pt
                    cy1 = cy0 + card_h_pt

                    # Top-Left L-mark
                    out_page.draw_line(fitz.Point(cx0 - crop_off_pt, cy0), fitz.Point(cx0 - crop_off_pt - crop_len_pt, cy0), color=color, width=line_width_pt, dashes=dashes, overlay=True)
                    out_page.draw_line(fitz.Point(cx0, cy0 - crop_off_pt), fitz.Point(cx0, cy0 - crop_off_pt - crop_len_pt), color=color, width=line_width_pt, dashes=dashes, overlay=True)

                    # Top-Right L-mark
                    out_page.draw_line(fitz.Point(cx1 + crop_off_pt, cy0), fitz.Point(cx1 + crop_off_pt + crop_len_pt, cy0), color=color, width=line_width_pt, dashes=dashes, overlay=True)
                    out_page.draw_line(fitz.Point(cx1, cy0 - crop_off_pt), fitz.Point(cx1, cy0 - crop_off_pt - crop_len_pt), color=color, width=line_width_pt, dashes=dashes, overlay=True)

                    # Bottom-Left L-mark
                    out_page.draw_line(fitz.Point(cx0 - crop_off_pt, cy1), fitz.Point(cx0 - crop_off_pt - crop_len_pt, cy1), color=color, width=line_width_pt, dashes=dashes, overlay=True)
                    out_page.draw_line(fitz.Point(cx0, cy1 + crop_off_pt), fitz.Point(cx0, cy1 + crop_off_pt + crop_len_pt), color=color, width=line_width_pt, dashes=dashes, overlay=True)

                    # Bottom-Right L-mark
                    out_page.draw_line(fitz.Point(cx1 + crop_off_pt, cy1), fitz.Point(cx1 + crop_off_pt + crop_len_pt, cy1), color=color, width=line_width_pt, dashes=dashes, overlay=True)
                    out_page.draw_line(fitz.Point(cx1, cy1 + crop_off_pt), fitz.Point(cx1, cy1 + crop_off_pt + crop_len_pt), color=color, width=line_width_pt, dashes=dashes, overlay=True)

        # 5. Grid divider lines across full sheet length/width
        if crop_mark_style == "grid":
            x_coords = []
            for c in range(cols):
                x0 = m_left_pt + c * (card_w_pt + gap_x_pt)
                x1 = x0 + card_w_pt
                x_coords.extend([x0, x1])

            y_coords = []
            for r in range(rows):
                y0 = m_top_pt + r * (card_h_pt + gap_y_pt)
                y1 = y0 + card_h_pt
                y_coords.extend([y0, y1])

            x_coords = sorted(list(set([round(x, 2) for x in x_coords])))
            y_coords = sorted(list(set([round(y, 2) for y in y_coords])))

            for x in x_coords:
                out_page.draw_line(fitz.Point(x, 0), fitz.Point(x, page_h_pt), color=color, width=line_width_pt, dashes=dashes, overlay=True)

            for y in y_coords:
                out_page.draw_line(fitz.Point(0, y), fitz.Point(page_w_pt, y), color=color, width=line_width_pt, dashes=dashes, overlay=True)
