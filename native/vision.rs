//! Temple console scanner, based on Affixsmith look.ts (MIT).
use super::*;
const G: usize = 20;
const L: usize = G * G * 3;
struct Ref {
    id: String,
    v: [f32; L],
    w: [f32; L],
    sum: f32,
}
struct Frame<'a> {
    w: usize,
    h: usize,
    p: &'a [u8],
    stride: usize,
    refs: Vec<Ref>,
}
fn reference(id: &str, p: &[u8], gray: bool) -> Ref {
    let mut v = [0.; L];
    let mut w = v;
    let mut sum = 0.;
    let mut mean = 0.;
    for k in 0..400 {
        let c = &p[k * 4..];
        let a = c[3] as f32 / 255.;
        if a < 0.25 {
            continue;
        }
        for j in 0..3 {
            let i = k * 3 + j;
            let color = if gray {
                0.3 * c[0] as f32 + 0.59 * c[1] as f32 + 0.11 * c[2] as f32
            } else {
                c[j] as f32
            };
            v[i] = color * a + 18. * (1. - a);
            w[i] = a;
            sum += a;
            mean += v[i] * a
        }
    }
    let mut len = 0.;
    for i in 0..L {
        v[i] -= mean / sum;
        len += w[i] * v[i] * v[i];
        v[i] *= w[i]
    }
    for x in &mut v {
        *x /= len.sqrt().max(1.)
    }
    Ref {
        id: id.into(),
        v,
        w,
        sum,
    }
}
#[derive(Default, Clone)]
struct Hit {
    id: String,
    x: f64,
    y: f64,
    score: f32,
    gap: f32,
}
impl Hit {
    fn sure(&self) -> bool {
        self.score >= 0.8 && self.gap >= 0.08 || self.score >= 0.7 && self.gap >= 0.18
    }
}
impl Frame<'_> {
    fn at(&self, x: f64, y: f64) -> [f64; 3] {
        let (i, j) = (x.round() as usize, y.round() as usize);
        if i >= self.w || j >= self.h {
            return [0.; 3];
        }
        std::array::from_fn(|k| self.p[self.stride * (j * self.w + i) + k] as f64)
    }
    fn find(&self, x: f64, y: f64, z: f64, radius: i32, step: f64, mode: u8) -> Hit {
        let mut best = Hit::default();
        let mut top = vec![0f32; self.refs.len()];
        for dy in -radius..=radius {
            for dx in -radius..=radius {
                let cx = x + dx as f64 * step;
                let cy = y + dy as f64 * step;
                if cx < z / 2.
                    || cy < z / 2.
                    || cx + z / 2. > self.w as f64
                    || cy + z / 2. > self.h as f64
                {
                    continue;
                }
                let mut v = [0f32; L];
                let edge = |x: f64, i: usize| (x - z / 2. + i as f64 * z / 20.).round() as usize;
                for j in 0..20 {
                    for i in 0..20 {
                        let o = (j * 20 + i) * 3;
                        let mut count = 0f32;
                        for yy in edge(cy, j)..edge(cy, j + 1) {
                            for xx in edge(cx, i)..edge(cx, i + 1) {
                                let n = (yy * self.w + xx) * self.stride;
                                for k in 0..3 {
                                    v[o + k] += self.p[n + k] as f32
                                }
                                count += 1.
                            }
                        }
                        for k in 0..3 {
                            v[o + k] /= count.max(1.)
                        }
                    }
                }
                for (k, t) in self.refs.iter().enumerate() {
                    if (t.id == "atziri") != (mode == 0) || mode == 2 && t.id == "architect" {
                        continue;
                    }
                    let (mut aa, mut ab, mut a) = (0f32, 0f32, 0f32);
                    for i in 0..L {
                        let b = v[i] * t.w[i];
                        a += b;
                        aa += v[i] * b;
                        ab += v[i] * t.v[i]
                    }
                    aa -= a * a / t.sum;
                    if aa < t.sum * 40. {
                        continue;
                    }
                    let score = ab / aa.sqrt();
                    top[k] = top[k].max(score);
                    if score > best.score {
                        best = Hit {
                            id: t.id.clone(),
                            score,
                            x: cx,
                            y: cy,
                            gap: 0.,
                        }
                    }
                }
            }
        }
        best.gap = best.score
            - self
                .refs
                .iter()
                .zip(top)
                .filter(|(r, _)| r.id != best.id)
                .map(|(_, x)| x)
                .fold(0., f32::max);
        best
    }
    fn floor(&self, x: f64, y: f64, h: f64) -> [f64; 3] {
        let (mut a, mut b, mut lo, mut hi) = (0., 0., 255f64, 0f64);
        for (m, n) in [(0.12, 0.12), (0.08, 0.12), (0.12, 0.08)] {
            for u in [-m, m] {
                for v in [-n, n] {
                    let p = self.at(x + (u + v) * h * 0.04836, y + (u - v) * h * 0.04142);
                    a += p[1];
                    b += p[0] - p[2];
                    lo = lo.min(p[1]);
                    hi = hi.max(p[1]);
                }
            }
        }
        [a / 12., b / 12., hi - lo]
    }
    fn road(&self, x: f64, y: f64, h: f64) -> (f64, u32) {
        let mut sum = 0.;
        let mut mask = 0;
        for (i, (a, b)) in [(0., 1.), (1., 0.), (0., -1.), (-1., 0.)]
            .into_iter()
            .enumerate()
        {
            let line = |start: f64, points: &[f64], along: bool| {
                points
                    .iter()
                    .map(|&t| {
                        (0..7)
                            .map(|j| {
                                let q = start + j as f64 * 0.02;
                                let (t, q) = if along { (q, t) } else { (t, q) };
                                let u = a * q + b * t;
                                let v = b * q + a * t;
                                let p =
                                    self.at(x + (u + v) * h * 0.04836, y + (u - v) * h * 0.04142);
                                p[1] - p[2]
                            })
                            .fold(-99., f64::max)
                    })
                    .sum::<f64>()
                    / points.len() as f64
            };
            let wall = line(0.14, &[-0.13, -0.09, -0.05, 0.05, 0.09, 0.13], false);
            let arm =
                line(0.14, &[0.26, 0.3, 0.34], true).min(line(-0.26, &[0.26, 0.3, 0.34], true));
            if arm > wall {
                mask |= 1 << i
            }
            sum += wall.max(arm)
        }
        (sum, mask)
    }
    fn tier(&self, x: f64, y: f64, h: f64, light: f64) -> usize {
        let k = h / 1125.;
        let ink = |i: usize, low: i32, hi: i32| {
            (low..=hi)
                .map(|j| {
                    let p = self.at(x + (8 + i) as f64 * k, y + j as f64 * k);
                    p[0].max(p[1])
                })
                .sum::<f64>()
                / (hi - low + 1) as f64
        };
        let p: [f64; 25] = std::array::from_fn(|i| ink(i, 13, 18));
        let peak = |a, b| {
            (a..=b)
                .max_by(|&i: &usize, &j| p[i].total_cmp(&p[j]))
                .unwrap()
        };
        let low = |a, b| p[a..b].iter().copied().fold(255., f64::min);
        let a = peak(0, 6);
        let b = peak(a + 4, a + 7);
        let c = peak(b + 4, b + 7);
        let deep = 23. * (light / 90.).min(1.2);
        let valley = low(a + 1, b);
        if p[a].min(p[b]) - valley < deep {
            return 1;
        }
        if (b + 2..=b + 4).map(|i| ink(i, 18, 20)).fold(0., f64::max)
            - ink(b, 18, 20).max(ink(b + 6, 18, 20))
            > deep
        {
            return 4;
        }
        if p[c] - low(b + 1, c).max(low(c + 1, c + 5)) >= deep.max(0.6 * (p[a].min(p[b]) - valley))
        {
            3
        } else {
            2
        }
    }
    fn read(&self, h: f64, top: f64) -> Option<Value> {
        let (sx, sy, z) = (h * 0.04836, h * 0.04142, h * 0.0382);
        let q = self.find(
            self.w as f64 / 2. + 5. * sx,
            top + h * 0.6484 - 9. * sy,
            z,
            9,
            h * 0.004,
            0,
        );
        if q.score < 0.48 {
            return None;
        }
        let q = self.find(q.x, q.y, z, 4, h * 0.001, 0);
        if q.score < 0.75 {
            return None;
        }
        let (x, y) = (q.x - 9. * sx, q.y + 9. * sy);
        let light = self.floor(x, y, h);
        let brightness = self.road(x, y, h).0;
        if light[0] < 7. || light[1] < 3. || brightness < 18. {
            return None;
        }
        let mut board = vec![Value::Null; 81];
        let mut exits = json!({});
        let mut tier = vec![0; 81];
        let mut lit = vec![];
        let mut unclear = vec![];
        let mut spots = vec![];
        let road = |p, q| {
            let f = self.floor(p, q, h);
            let (l, e) = self.road(p, q, h);
            (
                if f[0] >= light[0] * 0.5
                    && f[1] >= light[1] * 0.4
                    && f[2] <= light[0] * 1.1
                    && l >= brightness * 0.42
                {
                    Some(e)
                } else {
                    None
                },
                l / brightness - 0.3 * f[2] / light[0],
            )
        };
        for i in 0..81 {
            let a = (i % 9) as f64 - 4.;
            let b = 8. - (i / 9) as f64;
            let (p, q) = (x + (a + b) * sx, y + (a - b) * sy);
            spots.push([p / self.w as f64, q / self.h as f64]);
            let hit = self.find(p, q, z, 2, z * 0.045, 1);
            let mut green = 0;
            let mut gold = 0;
            for u in [-1., 1.] {
                for v in [-1., 1.] {
                    for j in 0..6 {
                        let m = j as f64 / 6.;
                        let mut g = -255f64;
                        let mut t = -255f64;
                        for s in 34..=50 {
                            let d = s as f64 * 0.02;
                            let c = self.at(p + u * m * sx * d, q + v * (1. - m) * sy * d);
                            // The game uses olive green. Cyan HUD outlines have blue > red.
                            if c[0]>c[2] {g = g.max(c[1] - c[0]);}
                            t = t.max(c[1] - c[2])
                        }
                        if g > 8. {
                            green += 1
                        }
                        if t > brightness * 0.13 {
                            gold += 1
                        }
                    }
                }
            }
            if green >= 15 {
                lit.push(i);
                continue;
            }
            // Built rooms can be drawn smaller than cards, especially beside
            // tier numerals. Retry only occupied-looking diamonds. Compare
            // different IDs across scales before accepting a new winner.
            let mut hit=hit;
            if !hit.sure() && gold>=15 && self.floor(p,q,h)[2]>light[0] {
                for scale in [0.96,0.90,1.04] {
                    let mut alt=self.find(p,q,z*scale,3,z*0.026,1);
                    if alt.score>hit.score {
                        if alt.id!=hit.id { alt.gap=alt.gap.min(alt.score-hit.score); }
                        hit=alt;
                    } else if alt.id!=hit.id {
                        hit.gap=hit.gap.min(hit.score-alt.score);
                    }
                }
            }
            if hit.sure() {
                board[i] = json!(hit.id);
                tier[i] = self.tier(p, q, h, brightness)
            } else if let Some(e) = road(p, q).0 {
                board[i] = json!("path");
                tier[i] = 1;
                exits[i.to_string()] = json!(e)
            } else if gold >= 15 && self.floor(p, q, h)[2] > light[0] {
                unclear.push(i)
            }
        }
        if board[76] != "path" {
            return None;
        }
        let mut best = 0.;
        let mut hand = vec![];
        let mut unsure = 0;
        let mut selected=None;
        for cx in [h * 0.2624, x + (0.2624 - 16. / 18. + 0.1929) * h] {
            let mut found = vec![];
            for m in -5..=5 {
                let cy = y + (0.4862 - 0.6484 + 0.05015 * m as f64) * h;
                let mut hit = self.find(cx, cy, z, 4, h * 0.003, 2);
                if hit.score > 0.5 {
                    hit = self.find(hit.x, hit.y, z, 2, h * 0.001, 2)
                }
                if hit.sure() {
                    found.push(json!({"k":hit.id}));
                    continue;
                }
                let mut mx = -99.;
                let mut arm = None;
                for j in -6..=6 {
                    for i in -3..=3 {
                        let (e, l) = road(cx + i as f64 * h * 0.0018, cy + j as f64 * h * 0.0018);
                        if l > mx {
                            mx = l;
                            arm = e
                        }
                    }
                }
                found.push(match arm {
                    Some(e) if e.count_ones() > 1 => json!({"k":"path","exits":e}),
                    _ if mx > 0.42 => json!("?"),
                    _ => Value::Null,
                })
            }
            for n in 1..=6 {
                let mut cards = vec![];
                let mut score = 0.;
                let mut odd = 0;
                for j in 0..n {
                    let c = &found[6 - n + 2 * j];
                    if c.is_null() {
                        score -= 2.
                    } else if c == "?" {
                        odd += 1;
                        score += 0.4
                    } else {
                        score += 1.;
                        cards.push(c.clone())
                    }
                }
                if score > 0. && score >= best {
                    best = score;
                    hand = cards;
                    unsure = odd;
                    // Sample the gold selection rim, excluding the icon itself.
                    let active:Vec<_>=(0..n).filter(|&j| {
                        let cy=y+(0.4862-0.6484+0.05015*((6-n+2*j) as f64-5.))*h;
                        let mut bright=0;
                        for dx in -40i32..=40 {
                            for dy in -34i32..=34 {
                                let d=dx.abs() as f64/37.+dy.abs() as f64/32.;
                                if !(0.83..1.15).contains(&d){continue;}
                                let [r,g,b]=self.at(cx+dx as f64*h/720.,cy+dy as f64*h/720.);
                                if r>162. && g>116. && r-b>62. {bright+=1;}
                            }
                        }
                        bright>115
                    }).collect();
                    selected=if active.len()==1 && odd==0 && hand.len()==n {Some(active[0])} else {None};
                }
            }
            if (cx - x - (0.2624 - 16. / 18. + 0.1929) * h).abs() < 2. {
                break;
            }
        }
        Some(
            json!({"board":board,"exits":exits,"spots":spots,"selected_card":selected,"tier":tier,"unclear":unclear,"lit":lit,"hand":hand,"unsure":unsure}),
        )
    }
}
pub fn scan(s: &Value, p: &[u8]) -> Value {
    let w = s["w"].as_u64().unwrap() as usize;
    let h = s["h"].as_u64().unwrap() as usize;
    let ids = s["icons"].as_array().unwrap();
    let stride = if s["rgb"] == true { 3 } else { 4 };
    if w > 3200 || h > 1600 || w < 640 || h < 400 || p.len() != stride * w * h + 1600 * ids.len() {
        return Value::Null;
    }
    let mut refs = vec![];
    for (k, id) in ids.iter().enumerate() {
        let key = id.as_str().unwrap();
        let data = &p[stride * w * h + k * 1600..];
        refs.push(reference(key, data, false));
        if matches!(
            key,
            "architect"
                | "atziri"
                | "key"
                | "currency"
                | "gem"
                | "augment"
                | "tablet"
                | "unique"
                | "extract"
                | "water"
                | "mountain"
                | "grass"
                | "forest"
                | "swamp"
                | "desert"
        ) {
            refs.push(reference(key, data, true))
        }
    }
    let img = Frame { w, h, p, refs, stride };
    let height = h as f64;
    let mut sizes = vec![(height, 0.)];
    let wide = w as f64 * 9. / 16.;
    if wide < height - 2. {
        sizes.push((wide, (height - wide) / 2.))
    }
    sizes.push((height - 32., 31.));
    sizes
        .into_iter()
        .find_map(|(h, top)| img.read(h, top))
        .unwrap_or(Value::Null)
}
