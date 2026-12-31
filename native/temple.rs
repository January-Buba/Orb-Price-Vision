//! Temple routing. Rules and beam search adapted from Affixsmith 0.35.0 (MIT).
use super::*;
use std::collections::{HashSet, VecDeque};
const START: usize = 76; // E9
const SNAKE_STARTS: [usize; 2] = [START-1, START+1]; // D9, F9
type Cells = [usize; 81];
#[derive(Clone, Copy)]
struct Card {
    k: usize,
    n: usize,
    ex: usize,
}
struct Room {
    id: String,
    one: bool,
    free: bool,
    once: bool,
    power: usize,
    by: Vec<(usize, usize)>,
    turns: Vec<(usize, usize)>,
    link: Vec<bool>,
    fx: [usize; 4],
    gives: [usize; 4],
    val: f64,
    biome: bool,
}
struct Rules {
    r: Vec<Room>,
    near: [Vec<(usize, usize)>; 81],
    path: usize,
    open: Vec<usize>,
    goal: String,
}
#[derive(Clone, Copy)]
struct Board {
    b: Cells,
    ex: Cells,
    more: [i32; 81],
}
#[derive(Clone)]
struct View {
    a: Board,
    kind: Cells,
    t: Cells,
    inside: [bool; 81],
    gap: Cells,
    lit: [bool; 81],
}
fn distance(i: usize, j: usize) -> usize {
    (i % 9).abs_diff(j % 9) + (i / 9).abs_diff(j / 9)
}
fn flag(v: &Value) -> bool {
    v.as_bool().unwrap_or(false)
}
fn num(v: &Value) -> usize {
    v.as_u64().unwrap_or(0) as usize
}
fn id(r: &[Room], k: &str) -> usize {
    r.iter().position(|x| x.id == k).unwrap_or(0)
}
fn vault(r: &Room) -> bool {
    r.free && !matches!(r.id.as_str(), "key" | "architect")
}
fn rules(s: &Value) -> Rules {
    let defs: Value = serde_json::from_str(include_str!("rooms.json")).unwrap();
    let mut names = vec![""];
    names.extend(defs.as_object().unwrap().keys().map(String::as_str));
    let key = |k: &str| names.iter().position(|x| *x == k).unwrap_or(0);
    let mut r = vec![];
    for &k in &names {
        let v = &defs[k];
        let mut link = vec![false; names.len()];
        let mut by = vec![];
        let mut turns = vec![];
        for (n, &other) in names.iter().enumerate() {
            if !v["by"][other].is_null() {
                by.push((n, num(&v["by"][other])));
                link[n] = true
            }
            if let Some(to) = v["turns"][other].as_str() {
                turns.push((n, key(to)));
                link[n] = true
            }
            if v["beside"]
                .as_array()
                .is_some_and(|x| x.iter().any(|a| a == other))
            {
                link[n] = true
            }
        }
        let fx = std::array::from_fn(|i| num(&v["fx"][i]));
        let gives = if v["gives"].is_array() {
            std::array::from_fn(|i| num(&v["gives"][i]))
        } else {
            fx
        };
        let rough = match k {
            "corruption" => 300.,
            "sacrificial" => 250.,
            "alchemy" => 200.,
            "thaumaturge" | "smithy" => 150.,
            _ => 0.,
        };
        let val = s["prices"][v["like"].as_str().unwrap_or("")]
            .as_f64()
            .filter(|x| *x > 0.)
            .unwrap_or(rough);
        r.push(Room {
            id: k.to_owned(),
            one: flag(&v["one"]),
            once: flag(&v["once"]),
            free: flag(&v["free"]),
            biome: v["biome"].is_string(),
            by,
            turns,
            link,
            fx,
            gives,
            val,
            power: num(&v["power"]),
        });
    }
    let near = std::array::from_fn(|i| {
        [-9, 1, 9, -1]
            .iter()
            .enumerate()
            .filter_map(|(d, o)| {
                let j = (i as i32 + o) as usize;
                (j < 81 && distance(i, j) == 1).then_some((j, d))
            })
            .collect()
    });
    Rules {
        r,
        near,
        path: key("path"),
        open: s["lit"].as_array().unwrap().iter().map(num).collect(),
        goal: s["goal"].as_str().unwrap_or("rush").to_owned(),
    }
}
impl Rules {
    fn name(&self, k: usize) -> &str {
        &self.r[k].id
    }
    fn links(&self, a: usize, b: usize) -> bool {
        a != 0
            && b != 0
            && (a == self.path
                || b == self.path
                || self.r[a].free
                || self.r[b].free
                || self.r[a].link[b]
                || self.r[b].link[a])
    }
    fn connected(&self, a: &Board, kind: &[usize;81], i: usize, j: usize, d: usize) -> bool {
        let b=&a.b;
        if b[i]==0 || b[j]==0 {return false;}
        let from=a.ex[i] & (1<<d)!=0;
        let to=a.ex[j] & (1<<((d+2)%4))!=0;
        if b[i]==self.path && b[j]==self.path {return from || to;}
        if self.name(b[i])=="generator" || self.name(b[j])=="generator" {
            if b[i]==self.path {return from;}
            if b[j]==self.path {return to;}
            let other=if self.name(b[i])=="generator" {j} else {i};
            return matches!(self.name(kind[other]),"thaumaturge"|"sacrificial");
        }
        self.links(b[i], b[j]) || self.links(kind[i], kind[j])
    }
    fn view(&self, a: Board) -> View {
        let b = &a.b;
        let kind = std::array::from_fn(|i| {
            self.near[i]
                .iter()
                .find_map(|&(j, _)| self.r[b[i]].turns.iter().find(|x| x.0 == b[j]).map(|x| x.1))
                .unwrap_or(b[i])
        });
        let mut inside = [false; 81];
        inside[START] = true;
        let mut q = VecDeque::from([START]);
        while let Some(i) = q.pop_front() {
            for &(j, d) in &self.near[i] {
                if !inside[j] && self.connected(&a,&kind,i,j,d) {
                    inside[j] = true;
                    q.push_back(j)
                }
            }
        }
        let tier = |i: usize, extra: usize| {
            let r = &self.r[kind[i]];
            if b[i] == 0 {
                return 0;
            }
            if r.one || b[i] == self.path {
                return 1;
            }
            let (mut n, mut group) = (1, 0usize);
            for &(k, max) in &r.by {
                let count = self.near[i].iter().filter(|&&(j, _)| kind[j] == k).count();
                if max > 2 {
                    group += count
                } else {
                    n += count.min(max)
                }
            }
            (((n + group.min(3).saturating_sub(1) + extra).min(3) as i32 + a.more[i]).clamp(1, 4))
                as usize
        };
        let mut t = std::array::from_fn(|i| tier(i, 0));
        let mut power = [0; 81];
        let mut lit = [false; 81];
        for i in 0..81 {
            if !inside[i] || self.name(kind[i]) != "generator" {
                continue;
            }
            let mut dist = [99; 81];
            dist[i] = 0;
            q.push_back(i);
            while let Some(j) = q.pop_front() {
                if dist[j] >= self.r[kind[i]].fx[t[i] - 1] {
                    continue;
                }
                for &(x, d) in &self.near[j] {
                    if dist[x] != 99 || j == i && b[x] != self.path
                        || b[x]!=0 && !self.connected(&a,&kind,j,x,d) {
                        continue;
                    }
                    dist[x] = dist[j] + 1;
                    lit[x] = true;
                    power[x] += 1;
                    if b[x] == self.path {
                        q.push_back(x)
                    }
                }
            }
        }
        let mut gap = [99; 81];
        for i in 0..81 {
            if power[i] > 0 {
                t[i] = tier(i, power[i].min(self.r[kind[i]].power))
            }
            if inside[i] {
                gap[i] = 0;
                // Compatible room chains can bridge to a boss without a
                // corridor. fits() checks actual compatibility at each move.
                if b[i] == self.path || (self.goal=="rush" && !self.r[b[i]].free) {
                    q.push_back(i)
                }
            }
        }
        while let Some(i) = q.pop_front() {
            for &(j, _) in &self.near[i] {
                if self.goal=="rush" && !inside[j] && b[j]!=0 && b[i]!=0 {
                    continue;
                }
                let d = gap[i] + usize::from(b[j] == 0);
                if gap[j] > d {
                    gap[j] = d;
                    if b[j] == 0 {
                        q.push_back(j)
                    }
                }
            }
        }
        View {
            a,
            kind,
            t,
            inside,
            gap,
            lit,
        }
    }
    fn fits(&self, v: &View, i: usize, c: Card) -> bool {
        let b = &v.a.b;
        let k = c.k;
        let r = &self.r[k];
        if b[i] != 0 || r.once && b.contains(&k) {
            return false;
        }
        // An upgrade relationship with a barracks does not by itself
        // supply an entrance to the Prosthetics Lab.
        if r.id=="synthflesh" {
            return self.near[i].iter().any(|&(j,_)| v.inside[j] &&
                (b[j]==self.path || self.name(b[j])=="surgeon"));
        }
        if r.free {
            return true;
        }
        self.near[i].iter().any(|&(j, d)| {
            v.inside[j]
                && if k == self.path {
                    b[j] == self.path && c.ex & (1 << d) != 0
                } else if r.id=="generator" {
                    b[j]==self.path && v.a.ex[j] & (1<<((d+2)%4))!=0
                } else if self.name(b[j])=="generator" {
                    matches!(r.id.as_str(),"thaumaturge"|"sacrificial")
                } else {
                    !self.r[b[j]].free
                        && (self.links(k, b[j]) || self.links(k, v.kind[j]))
                        && !(r.id == "golem"
                            && self.name(b[j]) == "smithy"
                            && self.near[j].iter().any(|&(x, _)| b[x] == k))
                }
        })
    }
    // Called only for cells rejected by the same placement rules as the search.
    fn blocked(&self,v:&View,i:usize,c:Card) -> &'static str {
        let room=&self.r[c.k];
        if v.a.b[i]!=0 {return "occupied";}
        if room.once && v.a.b.contains(&c.k) {return "unique";}
        if room.free {return "unlit";}
        if !self.near[i].iter().any(|&(j,_)|v.inside[j]) {return "isolated";}
        let road=self.near[i].iter().any(|&(j,_)|v.inside[j] && v.a.b[j]==self.path);
        if room.id=="synthflesh" {return "lab_access";}
        if room.id=="generator" || c.k==self.path {
            return if !road {"road"} else if c.k==self.path {"orientation"} else {"outlet"};
        }
        if room.id=="golem" && self.near[i].iter().any(|&(j,_)|v.inside[j]
            && self.name(v.a.b[j])=="smithy" && self.near[j].iter().any(|&(x,_)|v.a.b[x]==c.k)) {
            return "smithy";
        }
        "incompatible"
    }
    fn metrics(&self,v:&View) -> Value {
        let rooms:Vec<_>=(0..81).filter(|&i|v.kind[i]!=0 && v.kind[i]!=self.path
            && !self.r[v.kind[i]].biome && self.name(v.kind[i])!="reward").collect();
        let linked=rooms.iter().filter(|&&i|v.inside[i]).count();
        let high=rooms.iter().filter(|&&i|v.inside[i] && v.t[i]>=3).count();
        json!({"rooms":rooms.len(),"linked":linked,"high":high,"bonus":self.bonus(v)})
    }
    fn aims(&self, v: &View) -> Vec<(usize, &str)> {
        if self.goal == "vaults" {
            let mut a: Vec<_> = (0..81)
                .filter(|&i| vault(&self.r[v.a.b[i]]) && !self.r[v.a.b[i]].biome)
                .map(|i| (i, "vault"))
                .collect();
            a.sort_by_key(|x| v.gap[x.0]);
            return a;
        }
        if self.goal!="rush" {return vec![];}
        let mut a = vec![];
        for k in ["key", "architect"] {
            if let Some(i) = v.a.b.iter().position(|&n| self.name(n) == k) {
                a.push((i, k));
                break;
            }
        }
        // The Architect unlocks the card, not the route to Atziri.
        // Recompute from this board on every scan and simulated placement.
        if a.iter().any(|&(i,k)| k=="key" && v.inside[i]) {
            a.push((4, "atziri"));
        }
        a
    }
    fn total(&self, v: &View) -> f64 {
        (0..81)
            .filter(|&i| v.inside[i] && v.kind[i] != self.path && !self.r[v.kind[i]].one)
            .map(|i| {
                let r = &self.r[v.kind[i]];
                let t = v.t[i] - 1;
                let small = [1., 3., 7., 9.][t];
                if self.goal == "smithy" {
                    match r.id.as_str() {
                        "smithy" => [20., 80., 260., 280.][t],
                        "golem" => [10., 25., 40., 45.][t],
                        "generator" => [15., 25., 35., 35.][t],
                        _ => small,
                    }
                } else {
                    small
                        + r.val
                            * if t >= 2 {
                                1.
                            } else if t == 1 {
                                0.12
                            } else {
                                0.
                            }
                }
            })
            .sum()
    }
    // Future cards are unknown. Trace available space, never invent a legal hand.
    // Only draw edges that exist after this move, never a line between
    // unrelated consecutive cards. Unconnected free rooms have no route.
    fn trail(&self, v: &View, target: usize) -> Vec<usize> {
        if !v.inside[target] {return vec![];}
        let mut parent=[81usize;81];
        parent[START]=START;
        let mut queue=VecDeque::from([START]);
        while let Some(i)=queue.pop_front() {
            if i==target {break;}
            for &(j,d) in &self.near[i] {
                if parent[j]==81 && self.connected(&v.a,&v.kind,i,j,d) {
                    parent[j]=i;
                    queue.push_back(j);
                }
            }
        }
        let mut path=vec![target];
        let mut i=target;
        while i!=START {
            i=parent[i];
            if i==81 {return vec![];}
            path.push(i);
        }
        path.reverse();
        path
    }
    fn runway(&self, v:&View, tip:usize) -> Vec<usize> {
        let mut beam=vec![(0usize,tip,Vec::new())];
        let mut longest=vec![];
        for _ in 0..18 {
            let mut next=Vec::new();
            for (quality,last,path) in beam {
                for &(i,_) in &self.near[last] {
                    if v.a.b[i]!=0 || path.contains(&i) ||
                        self.near[i].iter().any(|&(j,_)| j!=last && (v.a.b[j]!=0 || path.contains(&j))) {
                        continue;
                    }
                    let mut line=path.clone();
                    line.push(i);
                    let edge=matches!(i%9,0|8) || matches!(i/9,0|8);
                    let straight=path.len()>=2 && path[path.len()-2]+i==2*last;
                    next.push((quality+usize::from(edge)+2*usize::from(straight),i,line));
                }
            }
            if next.is_empty(){break;}
            next.sort_by_key(|row|std::cmp::Reverse(row.0));
            next.truncate(12);
            longest=next[0].2.clone();
            beam=next;
        }
        longest
    }
    fn lost_cards(&self, v:&View, w:&View, rest:&[Card]) -> Vec<usize> {
        rest.iter().filter(|&&a|
            (0..81).any(|j| self.fits(v,j,a)) &&
            !(0..81).any(|j| self.fits(w,j,a))
        ).map(|a| a.n).collect()
    }
    fn score(&self, v: &View, w: &View, i: usize, c: Card, rest: &[Card]) -> f64 {
        let r = &self.r[c.k];
        let rush = self.goal == "rush";
        if self.goal=="snake" {
            // Extend a single reachable tip. Leave a gap between parallel runs.
            if !w.inside[i] || r.free {return -100.;}
            let links=|j:usize| self.near[j].iter().filter(|&&(x,d)|
                w.inside[x] && self.connected(&w.a,&w.kind,j,x,d)).map(|&(x,_)|x).collect::<Vec<_>>();
            let parents=links(i);
            if parents.len()!=1 {return -100.;}
            let mut last=i;
            let mut tip=parents[0];
            let mut depth=0;
            while tip!=START && depth<81 {
                let prev=links(tip);
                if prev.len()!=2 {break;}
                let next=if prev[0]==last {prev[1]} else {prev[0]};
                last=tip;
                tip=next;
                depth+=1;
            }
            // A pre-existing E8 corridor is not a snake. Only the two
            // side exits of E9 may anchor the unbranched chain.
            if tip!=START || !SNAKE_STARTS.contains(&last) {return -80.;}
            // Avoid backing the tip into a pocket when another lane is open.
            let space=self.near[i].iter().filter(|&&(j,_)|w.a.b[j]==0 &&
                self.near[j].iter().all(|&(x,_)|x==i || w.a.b[x]==0)).count();
            // Alternating runs, one empty row between lanes. If the preferred
            // turn is blocked, the tip and free-space checks still apply.
            let parent=parents[0];
            let row=parent/9;
            // The chain traced back to F9 follows the mirrored sweep.
            let mirrored=tip==START && last==SNAKE_STARTS[1];
            let west=((8-row)/2%2==0) != mirrored;
            let turn=if west {0} else {8};
            let follows=if row%2==1 || parent%9==turn {
                i+9==parent
            } else if west {i+1==parent} else {i==parent+1};
            return 25.+depth as f64*3.+if space==0 {-38.} else {5. + space.min(2) as f64}
                +if follows {9.} else {0.}
                +if c.k==self.path {0.} else {4.}
                +(self.total(w)-self.total(v)).clamp(0.,3.);
        }
        let off = (0..81)
            .filter(|&j| v.inside[j] && v.a.b[j] == self.path)
            .map(|j| distance(i, j))
            .min()
            .unwrap_or(9);
        if r.id == "key" {
            let far = self.near[i]
                .iter()
                .filter(|&&(j, _)| v.inside[j] && v.a.b[j] == self.path)
                .map(|&(j, _)| distance(j, 4))
                .min();
            return (if rush { 300. } else { 0. })
                + far.map_or(-((distance(i, 4) + 10 * v.gap[i].min(20)) as f64), |f| {
                    100. - 10. * f as f64
                });
        }
        if r.biome {
            return v.gap[i].min(20) as f64 * 0.1;
        }
        if vault(r) {
            return (if w.inside[i] {
                0.
            } else {
                60. - 6. * v.gap[i].abs_diff(2).min(20) as f64
            }) + (i % 9) as f64 * 0.01
                - (i / 9) as f64 * 0.01;
        }
        let mut change = self.total(w) - self.total(v);
        // Reward neighbouring rooms that actually upgrade, especially to tier III.
        if matches!(self.goal.as_str(), "farm"|"money") {
            for &(j,_) in &self.near[i] {
                if w.inside[j] && w.kind[j]!=self.path && w.t[j]>v.t[j] {
                    change+=if v.t[j]<3 && w.t[j]>=3 {6.} else {2.};
                }
            }
        }
        if self.goal == "farm" {
            let value = |view: &View| {
                self.bonus(view)
                    .into_iter()
                    .zip([1.5, 0.6, 0.25, 0.4, 0.25, 0.3, 0.6, 1.4, 0.65, 1., 1.5, 0.8])
                    .map(|(x, w)| x as f64 * w)
                    .sum::<f64>()
            };
            change += value(w) - value(v);
        }
        if rush || self.goal == "vaults" {
            let goals = self.aims(v);
            let next = goals.iter().find(|x| v.gap[x.0] > 0).map(|x| x.0);
            let diff = |j: usize| (v.gap[j] as f64 - w.gap[j] as f64).clamp(-9., 9.);
            let step = next.map_or(0., diff);
            if rush && next.is_some_and(|j| w.inside[j]) {
                return 1000. + step*100. + if c.k==self.path {5.} else {0.};
            }
            let side: f64 = if rush { 0. } else { goals
                .iter()
                .filter(|x| Some(x.0) != next)
                .map(|x| diff(x.0))
                .sum() };
            let road = c.k == self.path;
            let away = step > 0.
                && next.is_some_and(|g| {
                    !self.near[i]
                        .iter()
                        .any(|&(j, d)| c.ex & (1 << d) != 0 && distance(j, g) < distance(i, g))
                });
            return step * 100. + side * 8.
                - if away { 45. } else { 0. }
                - if step > 0. && !road { 25. } else { 0. }
                + (if step > 0. || side > 0. && road {
                    0.
                } else if road {
                    -30.
                } else {
                    3. * off.min(4) as f64
                })
                + (change * 0.2).min(6.);
        }
        let spots = |x: &View| (0..81).filter(|&j| x.lit[j] && x.a.b[j] == 0).count() as f64;
        let lost = self.lost_cards(v,w,rest).len();
        let took = v.lit[i]
            && r.power == 0
            && c.k != self.path
            && rest.iter().any(|x| self.r[x.k].power > 0);
        let ends =
            c.k != self.path && self.near[i].iter().filter(|&&(j, _)| w.inside[j]).count() < 2;
        change - 10. * lost as f64 - if took { 14. } else { 0. } - if ends { 0.5 } else { 0. }
            + if c.k == self.path {
                2. * (spots(w) - spots(v))
            } else {
                0.
            }
    }
    fn put(&self, v: &View, c: Card, i: usize) -> View {
        let mut a = v.a;
        a.b[i] = c.k;
        a.ex[i] = c.ex;
        self.view(a)
    }
    fn bonus(&self, v: &View) -> [usize; 12] {
        let mut result = [0; 12];
        let names = [
            "garrison",
            "commander",
            "armoury",
            "smithy",
            "generator",
            "synthflesh",
            "surgeon",
            "legion",
            "transcendent",
            "alchemy",
            "corruption",
            "sacrificial",
            "vault",
        ];
        for i in 0..81 {
            if !v.inside[i] {
                continue;
            }
            let r = &self.r[v.kind[i]];
            let Some(n) = names.iter().position(|&k| k == r.id) else {
                continue;
            };
            let booster = match n {
                0..=3 | 7 => "golem",
                10..=12 => "thaumaturge",
                _ => "spymaster",
            };
            let more: usize = (0..81)
                .filter(|&j| v.inside[j] && self.name(v.kind[j]) == booster)
                .map(|j| self.r[v.kind[j]].fx[v.t[j] - 1])
                .sum();
            result[if n == 12 { 9 } else { n }] += r.gives[v.t[i] - 1] * (100 + more) / 100;
        }
        result
    }
}
pub fn plan(s: &Value) -> Value {
    let r = rules(s);
    let key = |v: &Value| id(&r.r, v.as_str().unwrap_or(""));
    let mut board = Board {
        b: std::array::from_fn(|i| key(&s["board"][i])),
        ex: std::array::from_fn(|i| s["exits"][i.to_string()].as_u64().unwrap_or(15) as usize),
        more: [0; 81],
    };
    for i in s["unclear"].as_array().unwrap() {
        board.b[num(i)] = id(&r.r, "reward")
    }
    board.b[START] = r.path;
    if let Some(extra) = s["more"].as_array().filter(|x| x.len() == 81) {
        for i in 0..81 {
            board.more[i] = extra[i].as_i64().unwrap_or(0).clamp(-3, 3) as i32
        }
    } else {
        for _ in 0..4 {
            let v = r.view(board);
            for i in 0..81 {
                let t = num(&s["tier"][i]);
                if (1..=4).contains(&t) {
                    board.more[i] += t as i32 - v.t[i] as i32
                }
            }
        }
    }
    let v = r.view(board);
    let hand: Vec<_> = s["hand"]
        .as_array()
        .unwrap()
        .iter()
        .take(6)
        .enumerate()
        .map(|(n, x)| Card {
            k: key(&x["k"]),
            n,
            ex: x["exits"].as_u64().unwrap_or(15) as usize,
        })
        .filter(|c| c.k > 0)
        .collect();
    let selected=s["selected_card"].as_u64().map(|n|n as usize)
        .or_else(|| if hand.len()==1 && !r.open.is_empty(){Some(hand[0].n)}else{None})
        .filter(|&n|hand.iter().any(|c|c.n==n));
    let prior=s["snake_tip"].as_u64().filter(|&i|i<81).map(|i|i as usize);
    // Keep existing scanned/saved routes intact. Only restrict a new chain.
    let opening=r.goal=="snake" && !SNAKE_STARTS.iter().any(|&j| v.inside[j]);
    let mut blocked=vec![vec!["";81];6];
    for &card in &hand {
        for i in 0..81 {
            blocked[card.n][i]=r.blocked(&v,i,card);
        }
    }
    let mut beams = vec![(0f64, v.clone(), hand.clone(), Vec::<(Card,usize)>::new())];
    let mut best = vec![];
    let mut future=Vec::new();
    let mut choices = vec![vec![]; 6];
    let mut valid = vec![Vec::<usize>::new(); 6];
    for depth in 0..hand.len() {
        let mut next = vec![];
        for (score, w, left, steps) in &beams {
            let mut tried = HashSet::new();
            for &c in left {
                if depth > 0 && !tried.insert((c.k, c.ex)) {
                    continue;
                }
                let rest: Vec<_> = left.iter().copied().filter(|x| x.n != c.n).collect();
                let mut spots = vec![];
                for i in 0..81 {
                    // The live placement mask only applies to this card on
                    // this board. Never transfer it to a different card.
                    let chosen=depth==0 && selected==Some(c.n);
                    if chosen && !r.open.contains(&i) {
                        if w.a.b[i]==0 {blocked[c.n][i]="unlit";}
                        continue;
                    }
                    if r.fits(w, i, c) || (chosen && w.a.b[i]==0 && r.name(c.k)=="synthflesh") {
                        let after = r.put(w, c, i);
                        if !r.r[c.k].free && !after.inside[i] {continue;}
                        if r.goal=="snake" {
                            if opening && depth==0 && !SNAKE_STARTS.contains(&i) {
                                blocked[c.n][i]="snake_start";
                                continue;
                            }
                            if let Some(tip)=steps.last().map(|x|x.1).or(prior) {
                                if !r.near[i].iter().any(|&(j,d)| j==tip &&
                                    r.connected(&after.a,&after.kind,i,j,d)) {
                                    if depth==0 {blocked[c.n][i]="tip";}
                                    continue;
                                }
                            }
                        }
                        let gain = r.score(w, &after, i, c, &rest);
                        if depth==0 {
                            blocked[c.n][i]=if r.goal=="snake" && gain<0. {"branch"} else {""};
                        }
                        if r.goal=="snake" && gain<0. {continue;}
                        spots.push((gain, i, after));
                    }
                }
                spots.sort_by(|a, b| b.0.total_cmp(&a.0));
                if depth == 0 {
                    valid[c.n] = spots.iter().map(|x| x.1).collect();
                    for (score, i, after) in &spots {
                        let ups: Vec<_> = (0..81)
                            .filter(|&j| {
                                j != *i && (v.t[j] != after.t[j] || v.kind[j] != after.kind[j])
                            })
                            .map(|j| json!([j, v.t[j], after.t[j], r.name(after.kind[j])]))
                            .collect();
                        let lost=r.lost_cards(w,after,&rest);
                        let joins=r.near[*i].iter().filter(|&&(j,d)| w.inside[j] &&
                            r.connected(&after.a,&after.kind,*i,j,d)).count();
                        choices[c.n].push(json!({"lost":lost,"joins":joins,"i":i,"tier":after.t[*i],"ups":ups,"score":score,"after":r.bonus(after),"connected":after.inside[*i],"lit":after.lit[*i]}));
                    }
                }
                if depth==0 && selected.is_some_and(|n|n!=c.n) {continue;}
                let mut accepted=0;
                for (gain, i, after) in spots {
                    if r.goal=="snake" && gain<0. {continue;}
                    if r.goal=="rush" && r.name(c.k)!="key" {
                        let Some((target,_))=r.aims(w).into_iter().find(|&(j,_)| !w.inside[j]) else {continue;};
                        if !after.inside[target] && after.gap[target]>=w.gap[target] {continue;}
                    }
                    if accepted==5 {break;}
                    accepted+=1;
                    let mut path = steps.clone();
                    path.push((c, i));
                    next.push((
                        score + gain * (1. - depth as f64 * 0.002),
                        after,
                        rest.clone(),
                        path,
                    ))
                }
            }
        }
        next.sort_by(|a, b| b.0.total_cmp(&a.0));
        let mut seen = HashSet::new();
        beams = next
            .into_iter()
            .filter(|x| seen.insert((x.1.a.b, x.1.a.ex, if r.goal=="snake" {x.3.last().map(|p|p.1)} else {None})))
            .take(40)
            .collect();
        if beams.is_empty() {
            break;
        }
        if r.goal=="snake" {
            let mut highest=f64::NEG_INFINITY;
            for (score,view,_,line) in &beams {
                let route=r.runway(view,line.last().unwrap().1);
                let total=score+4.*route.len() as f64
                    - if route.is_empty() {20.} else {0.};
                if total>highest {
                    highest=total;
                    future=route;
                    best=line.clone();
                }
            }
        } else {
            best = beams[0].3.clone();
            if r.goal=="rush" {
                let (_,view,left,_)=&beams[0];
                if r.aims(view).iter().all(|&(i,_)|view.inside[i])
                    && !left.iter().any(|c|r.name(c.k)=="key") {
                    break;
                }
            }
        }
    }
    // Keep the side-panel recommendation aligned with the best multi-card line.
    if matches!(r.goal.as_str(), "snake" | "rush") {
        if let Some(&(card,first))=best.first() {
            choices[card.n].sort_by_key(|row|row["i"]!=first);
        }
    }
    let aims: Vec<_> = r
        .aims(&v)
        .iter()
        .map(|&(i, k)| json!({"cell":i,"what":k,"connected":v.inside[i],"gap":v.gap[i]}))
        .collect();
    let mut w = v.clone();
    let mut steps = vec![];
    while !best.is_empty() {
        let goal = r.aims(&w).iter().find(|x| w.gap[x.0] > 0).map(|x| x.0);
        if r.goal=="rush" && goal.is_none() && !best.iter().any(|(c,_)|r.name(c.k)=="key") {
            break;
        }
        let mut index = 0;
        if !(steps.is_empty() && selected.is_some()) && matches!(r.goal.as_str(), "rush" | "vaults") {
            if let Some(g) = goal {
                let mut gap = w.gap[g];
                for (n, &(c, i)) in best.iter().enumerate() {
                    if !r.fits(&w, i, c) {
                        continue;
                    }
                    if r.name(c.k) == "key" {
                        index = n;
                        break;
                    }
                    let z = r.put(&w, c, i).gap[g];
                    if z < gap {
                        gap = z;
                        index = n
                    }
                }
            }
        }
        let confirmed=steps.is_empty() && selected==Some(best[index].0.n) && r.open.contains(&best[index].1);
        if !confirmed && !r.fits(&w, best[index].1, best[index].0) {
            let Some(n) = best.iter().position(|&(c, i)| r.fits(&w, i, c)) else {
                break;
            };
            index = n
        }
        let (c, i) = best.remove(index);
        let z = r.put(&w, c, i);
        let ups: Vec<_> = (0..81)
            .filter(|&j| i != j && w.t[j] != z.t[j])
            .map(|j| json!([j, w.t[j], z.t[j]]))
            .collect();
        let progress: Vec<_> = r.aims(&z).iter().map(|&(target, what)| {
            json!({"what":what, "cell":target, "before":w.gap[target], "after":z.gap[target],
                   "connected":z.inside[target]})
        }).collect();
        let rest:Vec<Card>=hand.iter().copied().filter(|x| x.n!=c.n &&
            !steps.iter().any(|step:&Value|step["n"]==x.n)).collect();
        let lost=r.lost_cards(&w,&z,&rest);
        let joins=r.near[i].iter().filter(|&&(j,d)|w.inside[j] &&
            r.connected(&z.a,&z.kind,i,j,d)).count();
        let target=if r.goal=="rush" {
            r.aims(&z).into_iter().find(|&(j,_)|z.inside[j] && !w.inside[j]).map_or(i,|a|a.0)
        } else {i};
        let dead_end=r.goal=="snake" && r.runway(&z,i).is_empty();
        steps.push(json!({"trail":r.trail(&z,target),"lost":lost,"joins":joins,"dead_end":dead_end,
            "progress":progress,"k":r.name(c.k),"n":c.n,"i":i,"tier":z.t[i],"ups":ups,"before":r.bonus(&w),"after":r.bonus(&z)}));
        w = z
    }
    json!({"goal":r.goal,"blocked":blocked,"before":r.metrics(&v),"after":r.metrics(&w),"future":future,"choices":choices,"more":board.more.to_vec(),"steps":steps,"aims":aims,"valid":valid,"tier":v.t.to_vec(),"inside":v.inside.to_vec(),"kind":v.kind.iter().map(|&k|r.name(k)).collect::<Vec<_>>(),"bonus":r.bonus(&v)})
}
