//! Deterministic two-row combat, based on Affixsmith fight.ts and plan.ts, MIT.
use super::*;
use std::collections::HashMap;
#[derive(Clone, Copy, Default)]
struct Unit {
    n: f64,
    hp: f64,
    p: f64,
    hit: f64,
    traits: u64,
    ranged: bool,
    heal: bool,
    kind: u8,
    weak: u8,
    strong: u8,
    seed: usize,
}
const FLAGS: [&str; 26] = [
    "twice",
    "endurance",
    "inspires",
    "invigorates",
    "frontIntangible",
    "vampiric",
    "alone",
    "siphons",
    "givesFire",
    "givesLightning",
    "shield",
    "noShields",
    "intangible",
    "sturdy",
    "unholy",
    "noUnholy",
    "farFirst",
    "dazesClose",
    "dazesFar",
    "noDaze",
    "shortThrow",
    "stays",
    "leaves",
    "fire",
    "cold",
    "lightning",
];
impl Unit {
    fn has(self, i: usize) -> bool {
        self.n > 0. && self.traits & (1 << i) != 0
    }
    fn far(self) -> bool {
        self.ranged || self.has(16)
    }
    fn cost(self) -> f64 {
        if self.has(21) || self.has(22) {
            0.
        } else {
            self.n * self.p
        }
    }
    fn parse(x: &Value, seed: usize) -> Self {
        let t = &x["t"];
        let id = t["id"].as_str().unwrap_or("");
        let contains =
            |key: &str, k: &str| t[key].as_array().is_some_and(|a| a.iter().any(|v| v == k));
        let mut traits = 0;
        let mut kind = 0;
        for (i, k) in FLAGS.iter().enumerate() {
            if contains("has", k) {
                traits |= 1 << i
            }
        }
        for (i, k) in ["Human", "Beast", "Undead", "Gargantuan", "Lightweight"]
            .iter()
            .enumerate()
        {
            if contains("has", &format!("vs{k}")) {
                traits |= 1 << (26 + i)
            }
            if contains("kinds", k) {
                kind |= 1 << i
            }
        }
        let mask = |k| (0..3).fold(0u8, |a, i| a | ((contains(k, FLAGS[23 + i]) as u8) << i));
        Unit {
            traits,
            kind,
            weak: mask("weak"),
            strong: mask("strong"),
            n: x["n"].as_f64().unwrap_or(0.),
            hp: t["l"].as_f64().unwrap_or(1.),
            hit: t["d"].as_f64().unwrap_or(0.),
            p: t["p"].as_f64().unwrap_or(0.),
            ranged: t["ranged"] == true || t["ranged"] == 1,
            heal: id.starts_with("Ezomyte/PictShaman"),
            seed,
        }
    }
}
fn rnd(mut a: u32) -> impl FnMut() -> f64 {
    move || {
        a = a.wrapping_add(0x6d2b79f5);
        let mut t = (a ^ (a >> 15)).wrapping_mul(1 | a);
        t = t.wrapping_add((t ^ (t >> 7)).wrapping_mul(61 | t)) ^ t;
        (t ^ (t >> 14)) as f64 / 4294967296.
    }
}
struct Rules {
    pace: [f64; 16],
    approach: f64,
    wide: f64,
    behind: f64,
    near: f64,
    far: f64,
    daze: f64,
    given: f64,
    heal: f64,
    fall: f64,
    crowd: f64,
}
fn guesses(src: &Value, seed: u32, n: u32) -> Vec<Rules> {
    (0..n)
        .map(|k| {
            let mut r = rnd(seed * 7919 + k * 104729);
            let initial = (r() * 1e9) as u32;
            let pace = std::array::from_fn(|i| {
                let id = src["teams"][i / 8][i % 8]["t"]["id"].as_str().unwrap_or("");
                let mut q = rnd(id
                    .bytes()
                    .fold(initial, |h, c| (h ^ c as u32).wrapping_mul(16777619)));
                (0.28 * (-2. * (1. - q() * 0.98).ln()).sqrt() * (std::f64::consts::TAU * q()).cos())
                    .exp()
            });
            Rules {
                pace,
                approach: 1. + r() * 4.,
                wide: 20. + r() * 90.,
                behind: r() * 0.7,
                near: 0.6 + r() * 1.8,
                far: 0.2 + r() * 1.2,
                daze: 0.12 + r() * 0.48,
                given: 0.15 + r() * 0.45,
                heal: 0.2 + r() * 1.3,
                fall: 0.55 + r() * 0.45,
                crowd: 60. + r() * 100.,
            }
        })
        .collect()
}
type Side = [Unit; 8];
fn beside(i: usize, j: usize) -> bool {
    (i % 4).abs_diff(j % 4) + (i / 4).abs_diff(j / 4) == 1
}
fn fight(a: [Side; 2], r: &Rules) -> (bool, f64, f64, [f64;8]) {
    let mut full = [[0.; 8]; 2];
    let mut hit = full;
    let mut pass = [[[0.; 8]; 8]; 2];
    let mut weights = pass;
    for s in 0..2 {
        let own = a[s];
        let opp = a[1 - s];
        for i in 0..8 {
            let u = own[i];
            if u.n == 0. {
                continue;
            }
            let next = |k| (0..8).any(|j| beside(i, j) && own[j].has(k));
            let mut h = u.hp;
            let mut d = u.hit * r.pace[u.seed];
            if u.has(0) {
                d *= 2.
            }
            if next(1) {
                h *= 1.5
            }
            if (0..8).any(|j| j != i && (j / 4 == i / 4 || j % 4 == i % 4) && own[j].has(2)) {
                d *= 1.5
            }
            if i < 4 && own[i + 4].has(3) {
                d *= 2.
            }
            if u.has(5) && s == 0 {
                let f = 1. + 0.2 * (own.iter().filter(|x| x.has(5)).count() - 1) as f64;
                h *= f;
                d *= f
            }
            if u.has(6) && !(0..8).any(|j| beside(i, j) && own[j].n > 0.) {
                h *= 2.;
                d *= 2.
            }
            if opp[i % 4].has(7) || opp[i % 4 + 4].has(7) {
                h *= 0.5
            }
            full[s][i] = u.n * h;
            hit[s][i] = d;
            for j in 0..8 {
                let v = opp[j];
                let against = |k: usize| {
                    if v.weak & (1 << k) != 0 {
                        2.
                    } else if v.strong & (1 << k) != 0 {
                        0.5
                    } else {
                        1.
                    }
                };
                let extra = if !u.ranged && next(8) {
                    r.given * against(0)
                } else if !u.ranged && next(9) {
                    r.given * against(2)
                } else {
                    0.
                };
                let mut mult = (1u32 << (((u.traits >> 26) as u8 & v.kind).count_ones())) as f64;
                if u.ranged && v.has(10) && !(j < 4 && own[j].has(11)) {
                    mult *= 0.25
                }
                pass[s][i][j] = mult
                    * if let Some(e) = (0..3).find(|&k| u.has(23 + k)) {
                        against(e) + extra
                    } else if u.has(14) {
                        if v.has(15) {
                            0.
                        } else {
                            1.
                        }
                    } else {
                        extra
                            + if v.has(12) || j < 4 && opp[j + 4].has(4) {
                                0.1
                            } else if v.has(13) {
                                0.5
                            } else {
                                1.
                            }
                    };
                let away = (i % 4).abs_diff(j % 4)
                    + if u.has(16) {
                        if j < 4 {
                            3
                        } else {
                            0
                        }
                    } else {
                        usize::from(j >= 4)
                    };
                weights[s][i][j] = (-(if u.far() { r.far } else { r.near }) * away as f64).exp()
            }
        }
    }
    let mut now = full;
    let mut aim = weights;
    let mut fell = true;
    for turn in 0..150 {
        if fell {
            for s in 0..2 {
                let other = now[1 - s];
                for i in 0..8 {
                    let mut sum = 0.;
                    for j in 0..8 {
                        let x = if other[j] <= 0. || j >= 4 && other[j - 4] > 0. && !a[s][i].far() {
                            0.
                        } else {
                            weights[s][i][j]
                        };
                        aim[s][i][j] = x;
                        sum += x
                    }
                    if sum > 0. {
                        for j in 0..8 {
                            aim[s][i][j] /= sum
                        }
                    }
                }
            }
            fell = false
        }
        let mut power = [[0.; 8]; 2];
        let mut slow = power;
        let mut hurt = power;
        for s in 0..2 {
            for i in 0..8 {
                if now[s][i] <= 0. {
                    continue;
                }
                let u = a[s][i];
                let n = u.n * (now[s][i] / full[s][i]).powf(r.fall);
                power[s][i] = n;
                if u.has(17) || u.has(18) {
                    for j in 0..8 {
                        let v = a[1 - s][j];
                        let other = now[1 - s];
                        if other[j] <= 0.
                            || v.has(19)
                            || if u.has(18) {
                                j < 4 && other[4..].iter().any(|&h| h > 0.)
                            } else {
                                j >= 4 && other[j - 4] > 0.
                            }
                        {
                            continue;
                        }
                        slow[1 - s][j] += r.daze * (4. * n / v.n.max(1.)).min(1.)
                            / (1 + (i % 4).abs_diff(j % 4)) as f64;
                    }
                }
            }
        }
        for s in 0..2 {
            for i in 0..8 {
                let mut n = power[s][i];
                if n <= 0. {
                    continue;
                }
                let u = a[s][i];
                if !u.far() {
                    if (turn as f64) < r.approach {
                        continue;
                    }
                    n = n.min(
                        r.wide * (u.n / r.crowd).max(1.) / if u.kind & 8 != 0 { 2.5 } else { 1. },
                    );
                    if i >= 4 && now[s][i - 4] > 0. && !u.has(20) {
                        n *= r.behind
                    }
                }
                let out = n * hit[s][i] * (1. - slow[s][i].min(0.85));
                for j in 0..8 {
                    hurt[1 - s][j] += out * aim[s][i][j] * pass[s][i][j];
                    if u.heal && beside(i, j) && now[s][j] > 0. {
                        hurt[s][j] -= (out * r.heal).min(full[s][j] - now[s][j])
                    }
                }
            }
        }
        for s in 0..2 {
            for i in 0..8 {
                if now[s][i] > 0. {
                    now[s][i] -= hurt[s][i];
                    if now[s][i] <= full[s][i] * 0.004 {
                        now[s][i] = 0.;
                        fell = true
                    }
                }
            }
        }
        if fell && now.iter().any(|row| row.iter().all(|&x| x == 0.)) {
            break;
        }
    }
    let win = now[1].iter().all(|&x| x == 0.) && now[0].iter().any(|&x| x > 0.);
    let cost = a[0].iter().map(|u| u.cost()).sum::<f64>().max(1.);
    let depletion: [f64;8] = std::array::from_fn(|i| {
        if full[0][i] > 0. { (1. - now[0][i] / full[0][i]).clamp(0.,1.) } else { 0. }
    });
    let loss = (0..8)
        .map(|i| depletion[i] * a[0][i].cost())
        .sum::<f64>()
        / cost;
    (
        win,
        loss,
        now[1].iter().sum::<f64>() / full[1].iter().sum::<f64>().max(1.),
        depletion,
    )
}
fn chance<'a>(a: Side, b: Side, rules: impl Iterator<Item = &'a Rules>) -> (f64, f64) {
    let (mut wins, mut lost, mut all, mut n) = (0., 0., 0., 0.);
    for r in rules {
        let (win, l, _, _) = fight([a, b], r);
        all += l;
        n += 1.;
        if win {
            wins += 1.;
            lost += l
        }
    }
    (wins / n, if wins > 0. { lost / wins } else { all / n })
}
pub fn plan(s: &Value) -> Value {
    let side = |n: usize| std::array::from_fn(|i| Unit::parse(&s["teams"][n][i], 8 * n + i));
    let a: Side = side(0);
    let b: Side = side(1);
    // Keep an eight-card permutation. Swapping with the reserved slot
    // changes which troop stays in reserve, never the siege position.
    let siege = s["siege"].as_u64().filter(|v| (4..8).contains(v)).map(|v| v as usize);
    let mut roster=a.to_vec();
    if let Some(extra)=s["reserve"].as_array() {
        for (i,x) in extra.iter().take(32).enumerate() {
            roster.push(Unit::parse(x,i%8));
        }
    }
    let deploy = |order: [usize; 8]| {
        let mut army = order.map(|i| roster[i]);
        if let Some(slot) = siege {
            // Reserve the siege slot. Only the troops protecting it enter combat.
            army[slot] = Unit::default();
        }
        army
    };
    let search = guesses(s, 1, 14);
    let proof = guesses(s, 2, 160);
    let mut line = [0usize, 1, 2, 3, 4, 5, 6, 7];
    let body = |i: usize| a[i].n * a[i].hp + if a[i].ranged { 0. } else { 1e6 };
    line.sort_by(|&i, &j| body(j).total_cmp(&body(i)));
    let mut known = HashMap::new();
    let mut best = line;
    let mut top = f64::NEG_INFINITY;
    let mut score = |p: [usize; 8]| {
        *known.entry(p).or_insert_with(|| {
            let army = deploy(p);
            let penalty = army
                .iter()
                .enumerate()
                .map(|(i, u)| {
                    if Some(i) == siege {
                        0.
                    } else if i < 4 && u.far() {
                        0.09
                    } else if i >= 4 && !u.far() && !u.has(20) {
                        0.025
                    } else {
                        0.
                    }
                })
                .sum::<f64>();
            let guard = siege.map_or(0., |slot| {
                let u = army[slot-4];
                let hp = u.hp*u.n;
                let threat = b[slot].hp*b[slot].n + b[slot-4].hp*b[slot-4].n;
                0.06 * hp / (hp + threat + 1.)
            });
            search
                .iter()
                .map(|r| {
                    let (win, l, e, _) = fight([army, b], r);
                    if win {
                        1. + 0.6 * (1. - l)
                    } else {
                        0.5 * (1. - e)
                    }
                })
                .sum::<f64>()
                / 14.
                - penalty + guard
        })
    };
    for (front, back) in [(0, 0), (1, 2), (2, 1), (3, 3)] {
        let mut p = line;
        p[..4].rotate_right(front);
        p[4..].rotate_right(back);
        let mut v = score(p);
        loop {
            let mut next = p;
            for i in 0..8 {
                for j in i + 1..8 {
                    let mut q = p;
                    q.swap(i, j);
                    let value = score(q);
                    if value > v + 1e-9 {
                        v = value;
                        next = q
                    }
                }
            }
            if next == p {
                break;
            }
            p = next
        }
        if v > top {
            top = v;
            best = p
        }
    }
    // Compare finalists under identical assumptions. Include the card order as a reference.
    let original = [0usize, 1, 2, 3, 4, 5, 6, 7];
    let mut ranked: Vec<_> = known.keys().copied().collect();
    ranked.sort_by(|x,y| known[y].total_cmp(&known[x]).then(x.cmp(y)));
    let mut candidates = vec![original, best, line];
    candidates.extend(ranked.into_iter().take(6));
    candidates.sort();
    candidates.dedup();
    let evaluate=|order: [usize;8]| {
        let army=deploy(order);
        let mut health_lost=[0.;8];
        let mut wiped=[0.;8];
        let (mut wins,mut won_loss,mut total_loss,mut held)=(0.,0.,0.,0.);
        for rule in &proof {
            let (win,loss,_,health)=fight([army,b],rule);
            total_loss+=loss;
            for i in 0..8 {
                health_lost[i]+=health[i];
                if health[i]>=1. { wiped[i]+=1.; }
            }
            if win {
                wins+=1.;
                won_loss+=loss;
                if siege.is_some_and(|s| army[s-4].n>0. && health[s-4]<1.) { held+=1.; }
            }
        }
        let n=proof.len() as f64;
        (order,wins/n,if wins>0. {won_loss/wins} else {total_loss/n},held/n,health_lost.map(|x|x/n),wiped.map(|x|x/n))
    };
    let mut results: Vec<_> = candidates.iter().copied().map(evaluate).collect();
    results.sort_by(|x,y| y.1.total_cmp(&x.1).then(x.2.total_cmp(&y.2)));
    let winner=results[0];
    let safe=*results.iter().filter(|x| x.1+0.05>=winner.1 && x.1>0.)
        .min_by(|x,y| x.2.total_cmp(&y.2).then(y.1.total_cmp(&x.1))).unwrap_or(&winner);
    let reference=*results.iter().find(|x| x.0==original).unwrap();
    let mut plans=Vec::new();
    let mut modes=vec![("win",winner),("save",safe)];
    if siege.is_some() {
        let protected=*results.iter().max_by(|x,y|x.3.total_cmp(&y.3)
            .then(x.1.total_cmp(&y.1)).then(y.2.total_cmp(&x.2))).unwrap();
        modes.push(("guard",protected));
    }
    let mut trials=0;
    if roster.len()>8 {
        // Screen each swap with the same short sample, verify improvements on all trials.
        let mut current=winner;
        for extra in 8..roster.len() {
            let mut choice=current;
            let mut swaps=Vec::new();
            for slot in 0..8 {
                if Some(slot)==siege {continue;}
                let mut order=current.0;
                order[slot]=extra;
                let (win,loss)=chance(deploy(order),b,search.iter());
                swaps.push((order,win,loss));
                trials+=search.len();
            }
            swaps.sort_by(|x,y|y.1.total_cmp(&x.1).then(x.2.total_cmp(&y.2)));
            for (order,_,_) in swaps.into_iter().take(2) {
                let candidate=evaluate(order);
                trials+=proof.len();
                if candidate.1>choice.1 || (candidate.1==choice.1 && candidate.2+0.001<choice.2) {
                    choice=candidate;
                }
            }
            current=choice;
        }
        if current.0!=winner.0 {modes.push(("reserve",current));}
    }
    modes.push(("cards",reference));
    for (mode,(order,win,lost,guard_win,health_lost,wiped)) in modes {
        let own=deploy(order);
        // Measure the effect of removing each enemy under the same 40 rules.
        let baseline=chance(own,b,search.iter().chain(proof.iter().take(26)));
        let mut impact: Vec<_> = (0..8)
            .filter(|&i| b[i].n > 0.)
            .map(|i| {
                let mut enemy = b;
                enemy[i] = Unit::default();
                (i,chance(own, enemy, search.iter().chain(proof.iter().take(26))))
            })
            .collect();
        impact.sort_by(|x,y|y.1.0.total_cmp(&x.1.0).then(x.1.1.total_cmp(&y.1.1)));
        let first=impact.first().map(|x|x.0);
        let threats:Vec<_>=impact.iter()
            .filter(|(_,r)|r.0>baseline.0 || (r.0==baseline.0 && r.1+0.001<baseline.1))
            .take(2)
            .map(|(slot,r)|json!({"slot":slot,"gain":r.0-baseline.0,"saved":baseline.1-r.1}))
            .collect();
        let mut visible=order.map(|i|i as i32);
        if let Some(slot)=siege { visible[slot]=-2; }
        plans.push(json!({"mode":mode,"order":visible,"win":win,"lost":lost,"first":first,
            "wiped":wiped,"threats":threats,"guard_win":siege.map(|_|guard_win),"health_lost":health_lost}));
    }
    let mut summary=plans[0].clone();
    summary["played"]=json!(trials+known.len()*search.len()+results.len()*proof.len()
        +plans.len()*(1+b.iter().filter(|u|u.n>0.).count())*40);
    summary["samples"]=json!(proof.len());
    summary["candidates"]=json!(results.len());
    summary["plans"]=json!(plans);
    summary
}
