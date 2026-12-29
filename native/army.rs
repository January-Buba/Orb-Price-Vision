//! Matched portraits and quantity plaques, 1440-high normalized client.
use super::*;
struct Model {
    xy: Vec<(i32, i32)>,
    vectors: Vec<Vec<f32>>,
}
fn normalize(v: &mut [f32]) {
    let mean = v.iter().sum::<f32>() / v.len() as f32;
    let mut norm = 0.;
    for x in v.iter_mut() {
        *x -= mean;
        norm += *x * *x
    }
    let scale = norm.sqrt().max(0.00001);
    for x in v {
        *x /= scale
    }
}
fn dot(a: &[f32], b: &[f32]) -> f32 {
    let mut s = [0f32; 8];
    let m = a.len() / 8;
    for (x, y) in a.chunks_exact(8).zip(b.chunks_exact(8)) {
        for i in 0..8 {
            s[i] += x[i] * y[i]
        }
    }
    let mut v = s.iter().sum::<f32>();
    for i in m * 8..a.len() {
        v += a[i] * b[i]
    }
    v
}
impl Model {
    fn new(cards: &[u8], own: bool, partial: bool, coarse: bool) -> Self {
        let h = if own { 16 } else { 28 };
        let mut xy = vec![];
        let mut take = vec![];
        for y in 0i32..h {
            for x in 0i32..28 {
                if coarse && (x % 2 == 0 || y % 2 == 0) {
                    continue;
                }
                if own {
                    if !(2..26).contains(&x) || !(1..14).contains(&y) || y < 9 && x < 10 {
                        continue;
                    }
                } else if (2 * x - 27).pow(2) + (2 * y - 27).pow(2) >= 576 || partial && y < 15 {
                    continue;
                }
                xy.push((
                    (2 * x + 1) * (if own { 126 } else { 59 }) / 56,
                    (2 * y + 1) * (if own { 72 } else { 59 }) / (2 * h),
                ));
                take.push((y * 28 + x) as usize * 3);
            }
        }
        let vectors = cards
            .chunks_exact(h as usize * 28 * 3)
            .map(|p| {
                let mut v = vec![];
                for &j in &take {
                    for k in 0..3 {
                        v.push(p[j + k] as f32)
                    }
                }
                normalize(&mut v);
                v
            })
            .collect();
        Self { xy, vectors }
    }
}
struct Frame<'a> {
    rgb: &'a [u8],
    gray: &'a [u8],
    width: i32,
    height: i32,
    digits: &'a [u8],
}
impl Frame<'_> {
    fn sample(&self, m: &Model, x: i32, y: i32, v: &mut Vec<f32>) {
        v.clear();
        for &(u, t) in &m.xy {
            let i = ((y + t).clamp(0, self.height - 1) * self.width
                + (x + u).clamp(0, self.width - 1)) as usize
                * 3;
            v.extend(self.rgb[i..i + 3].iter().map(|&a| a as f32))
        }
        normalize(v)
    }
    fn count(&self, x: i32, y: i32, own: bool) -> Option<u32> {
        let (x, y, w, h) = if own {
            (x + 41, y + 80, 45, 20)
        } else {
            // Some portraits are offset from the number plaque. Locate its
            // bright top rule to keep the upper loop of 8 inside the crop.
            let top = (53..=68).find(|&dy| {
                y+dy>=0 && y+dy<self.height && x>=0 && x+48<=self.width &&
                (12..48).filter(|&dx| self.gray[((y+dy)*self.width+x+dx) as usize]>175).count()>=33
            });
            match top {
                Some(dy) => (x+6, y+dy+2, 48, 23),
                None => (x+5, y+66, 49, 21),
            }
        };
        if x < 0 || y < 0 || x + w > self.width || y + h > self.height {
            return None;
        }
        let at = |u: i32, v: i32| self.gray[((y + v) * self.width + x + u) as usize];
        let mut votes = vec![];
        let thresholds: &[u8] = if own {
            &[85, 95, 105, 115, 125, 135]
        } else {
            &[105, 130, 155, 182]
        };
        'threshold: for &thr in thresholds {
            let mut col: Vec<_> = (0..w)
                .map(|a| (0..h).filter(|&b| at(a, b) > thr).count())
                .collect();
            col.push(0);
            let mut left = 0;
            let mut parts = vec![];
            for i in 0..=w {
                if col[i as usize] > 0 {
                    continue;
                }
                if !own && (20..=30).contains(&(i - left)) {
                    let mid = (i + left) / 2;
                    let cut = (mid - 2..=mid + 2)
                        .min_by_key(|&j| col[j as usize])
                        .unwrap();
                    if col[cut as usize] <= 2 {
                        parts.push((left, cut));
                        left = cut + 1
                    }
                }
                if i > left {
                    parts.push((left, i))
                }
                left = i + 1
            }
            let mut number = 0;
            for (l, r) in parts {
                let mut rows = (0..h).filter(|&b| (l..r).any(|a| at(a, b) > thr));
                let Some(top) = rows.next() else { continue };
                let end = rows.next_back().unwrap_or(top);
                if end - top < 5 {
                    continue;
                }
                if r - l > 16 || number >= 1000 {
                    continue 'threshold;
                }
                let digit = if r - l <= 4 {
                    1
                } else {
                    let mut v = vec![];
                    for b in 0..15 {
                        for a in 0..10 {
                            let mut sum = 0.;
                            let mut weight = 0.;
                            let xx = (a as f32 + 0.5) * (r - l) as f32 / 10. - 0.5 + l as f32;
                            let yy =
                                (b as f32 + 0.5) * (end - top + 1) as f32 / 15. - 0.5 + top as f32;
                            for j in
                                (yy.floor() as i32 - 1).max(top)..=(yy.ceil() as i32 + 1).min(end)
                            {
                                for i in (xx.floor() as i32 - 1).max(l)
                                    ..=(xx.ceil() as i32 + 1).min(r - 1)
                                {
                                    let t = (1.
                                        - (xx - i as f32).abs() / ((r - l) as f32 / 10.).max(1.))
                                    .max(0.)
                                        * (1.
                                            - (yy - j as f32).abs()
                                                / ((end - top + 1) as f32 / 15.).max(1.))
                                        .max(0.);
                                    sum += t * at(i, j) as f32;
                                    weight += t;
                                }
                            }
                            v.push((sum / weight).round())
                        }
                    }
                    normalize(&mut v);
                    let mut scores = [-1f32; 10];
                    for (i, refdata) in self.digits.chunks_exact(600).enumerate() {
                        let mut value = 0.;
                        for (k, f) in refdata.chunks_exact(4).enumerate() {
                            value += v[k] * f32::from_le_bytes(f.try_into().unwrap())
                        }
                        scores[i % 10] = scores[i % 10].max(value)
                    }
                    let index = (0..10)
                        .max_by(|&a, &b| scores[a].total_cmp(&scores[b]))
                        .unwrap();
                    let best = scores[index];
                    scores[index] = -1.;
                    if best < 0.43 || best - scores.into_iter().fold(-1., f32::max) < 0.055 {
                        continue 'threshold;
                    }
                    index as u32
                };
                if number == 0 && digit == 0 {
                    continue 'threshold;
                }
                number = number * 10 + digit;
            }
            if number > 0 {
                votes.push(number)
            }
        }
        votes.iter().copied().find(|x| {
            let n = votes.iter().filter(|y| *y == x).count();
            n >= 2 && n * 2 > votes.len()
        })
    }
    fn locate(&self, own: bool, center: f64, templates: &[u8]) -> Vec<Value> {
        let pos = |i: i32| {
            let (r, c) = (i / 4, i % 4);
            if own {
                (85 + 135 * c, 1210 + 117 * r)
            } else {
                (
                    (center - 386. + 320.3 * c as f64 + 145.5 * r as f64).round_ties_even() as i32,
                    151 + 240 * c - 106 * r,
                )
            }
        };
        let model = |partial, coarse| Model::new(templates, own, partial, coarse);
        let mut out = vec![Value::Null; 8];
        let mut temp = vec![];
        let mut origin = (0, 0);
        for coarse in [true, false] {
            let models = [model(false, coarse), model(true, coarse)];
            if coarse {
                let radius = if own { 40 } else { 32 };
                let mut top = 0.;
                let mut high = 0f32;
                for dx in (-radius..=radius).step_by(4) {
                    for dy in (-radius..=radius).step_by(4) {
                        let mut sum = 0.;
                        for i in 0..8 {
                            let (x, y) = pos(i);
                            let m = &models[usize::from(y < 70)];
                            self.sample(m, x + dx, y + dy, &mut temp);
                            let score = m.vectors.iter().map(|v| dot(v, &temp)).fold(0., f32::max);
                            high = high.max(score);
                            sum += (score - 0.45).max(0.)
                        }
                        if sum > top {
                            top = sum;
                            origin = (dx, dy)
                        }
                    }
                }
                if high < 0.48 {
                    return out;
                }
            } else {
                for i in 0..8 {
                    let (x, y) = pos(i);
                    let m = &models[usize::from(y < 70)];
                    let mut best = vec![(0f32, 0, 0); m.vectors.len()];
                    for dx in -6..=6 {
                        for dy in -6..=6 {
                            let (x, y) = (x + origin.0 + dx, y + origin.1 + dy);
                            self.sample(m, x, y, &mut temp);
                            for (j, v) in m.vectors.iter().enumerate() {
                                let f = dot(v, &temp);
                                if f > best[j].0 {
                                    best[j] = (f, x, y)
                                }
                            }
                        }
                    }
                    let k = (0..best.len())
                        .max_by(|&a, &b| best[a].0.total_cmp(&best[b].0))
                        .unwrap();
                    let (score, x, y) = best[k];
                    best[k].0 = 0.;
                    if score < (if own { 0.65 } else { 0.55 })
                        || best.iter().any(|a| score - a.0 < 0.055)
                    {
                        continue;
                    }
                    if !own {
                        if x < 0 || y < 0 || x + 53 > self.width || y + 85 > self.height {
                            continue;
                        }
                        let (mut dark, mut bright) = (0, 0);
                        for row in y + 67..y + 85 {
                            for col in x + 6..x + 53 {
                                let o = ((row * self.width + col) * 3) as usize;
                                let v = *self.rgb[o..o + 3].iter().max().unwrap();
                                dark += usize::from(v < 60);
                                bright += usize::from(v > 125)
                            }
                        }
                        if dark < 305 || bright < 19 {
                            continue;
                        }
                    }
                    out[i as usize] = json!([k, x, y, self.count(x, y, own)])
                }
            }
        }
        out
    }
}
pub fn scan(s: &Value, p: &[u8]) -> Value {
    let w = s["w"].as_u64().unwrap() as usize;
    let h = s["h"].as_u64().unwrap() as usize;
    let n = s["n"].as_u64().unwrap() as usize;
    if w > 6500
        || w < 640
        || !(1438..=1442).contains(&h)
        || n == 0
        || n > 250
        || p.len() != 4 * w * h + 12000 + n * 28 * 44 * 3
    {
        return Value::Null;
    }
    let (rgb, p) = p.split_at(w * h * 3);
    let (gray, p) = p.split_at(w * h);
    let (digits, p) = p.split_at(12000);
    let (cards, round) = p.split_at(n * 28 * 16 * 3);
    let frame = Frame {
        width: w as i32,
        height: h as i32,
        rgb,
        gray,
        digits,
    };
    let own = frame.locate(true, 0., cards);
    if own.iter().all(Value::is_null) {
        return Value::Null;
    }
    let mut enemy = frame.locate(false, w as f64 / 2., round);
    if w < 2300 && enemy.iter().all(Value::is_null) {
        let (i, s) = own.iter().enumerate().find(|x| !x.1.is_null()).unwrap();
        enemy = frame.locate(
            false,
            1195. + s[1].as_f64().unwrap() - (135 * (i % 4)) as f64,
            round,
        )
    }
    if enemy.iter().all(Value::is_null) {
        return Value::Null;
    }
    json!([own, enemy])
}
