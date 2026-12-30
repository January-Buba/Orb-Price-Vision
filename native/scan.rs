//! Match NumPy's closing (zero outside on dilation, one on erosion) and
//! four-connected component order. Python owns the input and result buffers.
use std::slice;

fn integral(src: &[u8], w: usize, table: &mut [u32]) {
    let stride = w + 1;
    for (y, row) in src.chunks_exact(w).enumerate() {
        let mut sum = 0;
        for (x, &pixel) in row.iter().enumerate() {
            sum += pixel as u32;
            let i = y * stride + x + 1;
            table[i + stride] = sum + table[i];
        }
    }
}

fn morph(table: &[u32], w: usize, h: usize, r: usize, dst: &mut [u8], step: usize) {
    let stride = w + 1;
    for (y, row) in dst.chunks_mut(w.div_ceil(step)).enumerate() {
        let top = (y * step).saturating_sub(r);
        let bottom = (y * step + r + 1).min(h);
        for (x, pixel) in row.iter_mut().enumerate() {
            let left = (x * step).saturating_sub(r);
            let right = (x * step + r + 1).min(w);
            let n = table[bottom * stride + right] + table[top * stride + left]
                - table[top * stride + right]
                - table[bottom * stride + left];
            *pixel = if step == 1 {
                n > 0
            } else {
                n as usize == (bottom - top) * (right - left)
            } as u8;
        }
    }
}

/// Safety: input has w*h bytes of zero/one, out has cap*5 aligned u32 values.
/// Caller holds exclusive access to both buffers for the duration of this call.
#[no_mangle]
pub unsafe extern "C" fn scan_v1(
    input: *const u8,
    w: usize,
    h: usize,
    k: usize,
    out: *mut u32,
    cap: usize,
) -> i32 {
    if input.is_null()
        || out.is_null()
        || w == 0
        || h == 0
        || w > 16384
        || h > 16384
        || w * h > 16_777_216
        || k > 255
        || k % 2 == 0
        || cap > 2_000_000
    {
        return -1;
    }
    let mask = slice::from_raw_parts(input, w * h);
    let boxes = slice::from_raw_parts_mut(out, cap * 5);
    let mut table = vec![0u32; (w + 1) * (h + 1)];
    let mut tmp = vec![0; w * h];
    integral(mask, w, &mut table);
    morph(&table, w, h, k / 2, &mut tmp, 1);
    integral(&tmp, w, &mut table);
    let width = w.div_ceil(3);
    tmp.truncate(width * h.div_ceil(3));
    morph(&table, w, h, k / 2, &mut tmp, 3);
    let mut stack = Vec::new();
    let mut count = 0;
    for start in 0..tmp.len() {
        if tmp[start] == 0 {
            continue;
        }
        if count == cap {
            return -1;
        }
        let (mut l, mut t, mut r, mut b, mut area) = (width, h, 0, 0, 0);
        tmp[start] = 0;
        stack.push(start);
        while let Some(i) = stack.pop() {
            let (x, y) = (i % width, i / width);
            l = l.min(x);
            t = t.min(y);
            r = r.max(x + 1);
            b = b.max(y + 1);
            area += 1;
            let len = tmp.len();
            let mut visit = |j: usize| {
                if tmp[j] != 0 {
                    tmp[j] = 0;
                    stack.push(j);
                }
            };
            if x > 0 {
                visit(i - 1);
            }
            if x + 1 < width {
                visit(i + 1);
            }
            if i >= width {
                visit(i - width);
            }
            if i + width < len {
                visit(i + width);
            }
        }
        boxes[count * 5..count * 5 + 5]
            .copy_from_slice(&[l as u32, t as u32, r as u32, b as u32, area]);
        count += 1;
    }
    count as i32
}

// Keep the pixel stride and colour mode constant in the hot loop so LLVM
// can vectorize the comparisons. All differences have positive thresholds.
fn background_mask<const C: usize, const NAVY_ONLY: bool>(rgb: &[u8], mask: &mut [u8]) {
    for (px, bit) in rgb.chunks_exact(C).zip(mask.iter_mut()) {
        let (r, g, b) = (px[0], px[1], px[2]);
        let navy = (b > 22) & (b < 115) & (b.saturating_sub(r) > 14)
            & (b.saturating_sub(g) > 8) & (r < 48);
        let red = (r >= 28) & (r < 75) & (g < 20) & (b < 20)
            & (r.saturating_sub(g) > 22) & (r.saturating_sub(b) > 22);
        let gold = (r >= 42) & (r < 118) & (g >= 26) & (g < 78) & (b < 48)
            & (r.saturating_sub(g) > 14) & (g.saturating_sub(b) > 8);
        *bit = (navy | (!NAVY_ONLY & (red | gold))) as u8;
    }
}

/// Safety: src contains w*h*channels bytes. Output is w*h bytes for mask mode,
/// or (w+1)*(h+1) aligned u32 values for summed-area mode, with no aliasing.
#[no_mangle]
pub unsafe extern "C" fn background_v2(
    src: *const u8,
    w: usize,
    h: usize,
    channels: usize,
    out: *mut u8,
    mode: u8,
) -> i32 {
    if src.is_null()
        || out.is_null()
        || w == 0
        || h == 0
        || w > 16384
        || h > 16384
        || w * h > 16_777_216
        || !(3..=4).contains(&channels)
    {
        return -1;
    }
    let summed = mode & 1 != 0;
    let rgb = slice::from_raw_parts(src, w * h * channels);
    let classify: fn(&[u8], &mut [u8]) = match (channels, mode >= 2) {
        (3, false) => background_mask::<3, false>,
        (3, true) => background_mask::<3, true>,
        (_, false) => background_mask::<4, false>,
        (_, true) => background_mask::<4, true>,
    };
    if summed {
        // Only the previous sum row and the current mask row are needed.
        let stride = w + 1;
        let table = slice::from_raw_parts_mut(out as *mut u32, stride * (h + 1));
        table[..stride].fill(0);
        let mut row = vec![0; w];
        for (y, pixels) in rgb.chunks_exact(w * channels).enumerate() {
            classify(pixels, &mut row);
            let pair = &mut table[y * stride..(y + 2) * stride];
            pair[stride] = 0;
            integral(&row, w, pair);
        }
    } else {
        classify(rgb, slice::from_raw_parts_mut(out, w * h));
    }
    0
}

/// Safety: caller owns contiguous RGB(A), n rectangles of four u32 and n output bytes.
#[no_mangle]
pub unsafe extern "C" fn occupied_v1(
    src: *const u8,
    w: usize,
    h: usize,
    c: usize,
    boxes: *const u32,
    n: usize,
    out: *mut u8,
) -> i32 {
    if src.is_null()
        || boxes.is_null()
        || out.is_null()
        || w > 16384
        || h > 16384
        || w * h == 0
        || !(3..=4).contains(&c)
        || n > 4096
    {
        return -1;
    }
    let pixels = slice::from_raw_parts(src, w * h * c);
    let rects = slice::from_raw_parts(boxes, n * 4);
    let flags = slice::from_raw_parts_mut(out, n);
    for (rect, flag) in rects.chunks_exact(4).zip(flags) {
        let (l, t, r, b) = (
            rect[0] as usize,
            rect[1] as usize,
            rect[2] as usize,
            rect[3] as usize,
        );
        if r > w || b > h || l >= r || t >= b {
            return -1;
        }
        let size = (r - l) * (b - t);
        let (mut lit, mut blue) = (0usize, 0usize);
        for y in t..b {
            for px in pixels[(y * w + l) * c..(y * w + r) * c].chunks_exact(c) {
                lit += (px[0].max(px[1]).max(px[2]) > 30) as usize;
                blue += (px[2] > 21) as usize;
            }
            if lit * 25 > size || blue * 4 > size {
                break;
            }
        }
        *flag = (lit * 25 > size || blue * 4 > size) as u8;
    }
    0
}

mod army;
mod fight;
mod market;
mod temple;
mod vision;
use serde_json::{json, Value};
/// Input and output buffers are owned by the caller. A negative result indicates invalid input.
#[no_mangle]
pub unsafe extern "C" fn engine_v1(
    src: *const u8,
    n: usize,
    pixels: *const u8,
    len: usize,
    out: *mut u8,
    cap: usize,
) -> i32 {
    if src.is_null()
        || out.is_null()
        || n > 16_000_000
        || len > 100_000_000
        || (len > 0 && pixels.is_null())
    {
        return -1;
    }
    std::panic::catch_unwind(|| {
        let Ok(data) = serde_json::from_slice::<Value>(slice::from_raw_parts(src, n)) else {
            return -1;
        };
        let result = match data["op"].as_str() {
            // Reject ordinary scenery before attempting OCR on a vendor title.
            Some("header") if len > 0 && len % 3 == 0 => {
                let rgb = slice::from_raw_parts(pixels, len);
                let gold = rgb
                    .chunks_exact(3)
                    .filter(|p| p[0] > 175 && p[1] > 133 && p[1].saturating_sub(p[2]) > 24)
                    .count();
                json!(gold * 10 >= len / 3)
            }
            Some("temple") => temple::plan(&data),
            Some("army") if len > 0 => army::scan(&data, slice::from_raw_parts(pixels, len)),
            Some("review") => market::review(&data),
            Some("range") => market::range(&data),
            Some("floor") => market::floor(&data),
            Some("battle") => fight::plan(&data),
            Some("scan") if len > 0 => vision::scan(&data, slice::from_raw_parts(pixels, len)),
            _ => return -1,
        };
        let bytes = serde_json::to_vec(&result).unwrap();
        if bytes.len() > cap {
            return -2;
        }
        std::ptr::copy_nonoverlapping(bytes.as_ptr(), out, bytes.len());
        bytes.len() as i32
    })
    .unwrap_or(-1)
}

/// Snap rectangles to the best local background. Caller supplies a padded
/// integral image of (w+1)*(h+1) i32s, and n non-aliasing [x,y,w,h] rows.
#[no_mangle]
pub unsafe extern "C" fn snap_v1(
    table: *const i32, w: usize, h: usize, rows: *mut i32, n: usize, radius: i32,
) -> i32 {
    if table.is_null() || rows.is_null() || w > 16384 || h > 16384 ||
        n > 65536 || !(0..=96).contains(&radius) { return -1; }
    let ii = slice::from_raw_parts(table, (w+1)*(h+1));
    let rects = slice::from_raw_parts_mut(rows, n*4);
    if rects.iter().any(|&v| !(-65536..=65536).contains(&v)) { return -1; }
    let mut count=0;
    for i in 0..n {
        let (mut x,mut y,rw,rh)=(rects[i*4],rects[i*4+1],rects[i*4+2],rects[i*4+3]);
        let fraction=|a:i32,b:i32| {
            let x0=a.clamp(0,w as i32) as usize;
            let x1=(a+rw).clamp(0,w as i32) as usize;
            let y0=b.clamp(0,h as i32) as usize;
            let y1=(b+rh).clamp(0,h as i32) as usize;
            if x0>=x1 || y0>=y1 {return 0.;}
            let at=|x:usize,y:usize| ii[y*(w+1)+x] as f64;
            (at(x1,y1)-at(x1,y0)-at(x0,y1)+at(x0,y0))/((x1-x0)*(y1-y0)) as f64
        };
        let mut best=fraction(x,y);
        for (r,step,margin) in [(radius,3,0.01),(3,1,0.005)] {
            let mut top=(best,x,y);
            for dy in (-r..=r).step_by(step) {
                for dx in (-r..=r).step_by(step) {
                    let score=fraction(x+dx,y+dy);
                    if score>top.0 {top=(score,x+dx,y+dy);}
                }
            }
            if top.0>best+margin {(best,x,y)=top;}
        }
        if best>=0.06 {
            rects[count*4..count*4+4].copy_from_slice(&[x,y,rw,rh]);
            count+=1;
        }
    }
    count as i32
}
