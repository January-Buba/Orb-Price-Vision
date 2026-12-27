// Adapted from Affixsmith 0.35.0, MIT. See Affixsmith-LICENSE.txt.
const modules={'../lang.ts':{T:en=>en}};
// army/fight
modules['./fight.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.COLUMNS = exports.PLACES = void 0;
exports.fight = fight;
exports.guesses = guesses;
exports.PLACES = 8, exports.COLUMNS = 4;
const row = (i) => (i < exports.COLUMNS ? 0 : 1), col = (i) => i % exports.COLUMNS;
const beside = (i, j) => Math.abs(row(i) - row(j)) + Math.abs(col(i) - col(j)) === 1;
const inLine = (i, j) => i !== j && (row(i) === row(j) || col(i) === col(j));
/** Heal by what the game says about them; it isn't in the list of what they do. */
const HEALERS = new Set(['Ezomyte/PictShaman', 'Ezomyte/PictShamanUpgrade']);
const AGAINST = [['vsHuman', 'Human'], ['vsBeast', 'Beast'], ['vsUndead', 'Undead'], ['vsGargantuan', 'Gargantuan'], ['vsLightweight', 'Lightweight']];
const ELEMENTS = ['fire', 'cold', 'lightning'];
function ready(a, other, rules, enemy) {
    const on = Array.from({ length: exports.PLACES }, (_, i) => !!a[i] && a[i].n > 0), life = new Float64Array(exports.PLACES), hit = new Float64Array(exports.PLACES), given = Array(exports.PLACES).fill(null), thin = Array(exports.PLACES).fill(false);
    const has = (i, x) => on[i] && a[i].t.has.includes(x), places = on.flatMap((o, i) => (o ? [i] : []));
    const vampires = places.filter((i) => has(i, 'vampiric')).length;
    for (const i of places) {
        const t = a[i].t, next = places.filter((j) => beside(i, j)), line = places.filter((j) => inLine(i, j));
        let l = t.l, d = t.d * rules.pace(t.id);
        if (has(i, 'twice'))
            d *= 2;
        if (next.some((j) => has(j, 'endurance')))
            l *= 1.5;
        if (line.some((j) => has(j, 'inspires')))
            d *= 1.5;
        const back = i < exports.COLUMNS ? i + exports.COLUMNS : -1;
        if (back >= 0 && has(back, 'invigorates'))
            d *= 2;
        if (back >= 0 && has(back, 'frontIntangible'))
            thin[i] = true;
        if (has(i, 'vampiric') && !enemy) {
            l *= 1 + 0.2 * (vampires - 1);
            d *= 1 + 0.2 * (vampires - 1);
        }
        if (has(i, 'alone') && !next.length) {
            l *= 2;
            d *= 2;
        }
        if ([col(i), col(i) + exports.COLUMNS].some((j) => other[j] && other[j].n > 0 && other[j].t.has.includes('siphons')))
            l *= 0.5;
        if (!t.ranged)
            given[i] = next.some((j) => has(j, 'givesFire')) ? 'fire' : next.some((j) => has(j, 'givesLightning')) ? 'lightning' : null;
        life[i] = l;
        hit[i] = d;
    }
    return { on, life, hit, given, thin };
}
/** How much of a hit of a arrives at d. */
function through(a, given, d, thin, noShield, rules) {
    const against = (e) => (d.weak?.includes(e) ? 2 : d.strong?.includes(e) ? 0.5 : 1), own = ELEMENTS.find((e) => a.has.includes(e));
    let m = 1;
    for (const [x, k] of AGAINST)
        if (a.has.includes(x) && d.kinds.includes(k))
            m *= 2;
    if (a.ranged && d.has.includes('shield') && !noShield)
        m *= 0.25;
    const extra = given ? rules.given * against(given) : 0;
    if (own)
        return m * (against(own) + extra);
    if (a.has.includes('unholy'))
        return d.has.includes('noUnholy') ? 0 : m;
    return m * ((d.has.includes('intangible') || thin ? 0.1 : d.has.includes('sturdy') ? 0.5 : 1) + extra);
}
const TURNS = 150;
function fight(own, enemy, rules) {
    const armies = [own, enemy], sides = [ready(own, enemy, rules, false), ready(enemy, own, rules, true)];
    /** Life of every stack now and at the start. */
    const now = [new Float64Array(exports.PLACES), new Float64Array(exports.PLACES)], full = [new Float64Array(exports.PLACES), new Float64Array(exports.PLACES)];
    for (let s = 0; s < 2; s++)
        for (let i = 0; i < exports.PLACES; i++)
            if (sides[s].on[i])
                full[s][i] = now[s][i] = sides[s].life[i] * armies[s][i].n;
    // What a hit does only changes when a troop that breaks shields falls; it is counted once
    const pass = [0, 1].map((s) => {
        const a = armies[s], d = armies[1 - s], A = sides[s], D = sides[1 - s], m = new Float64Array(exports.PLACES * exports.PLACES);
        const breaks = [0, 1, 2, 3].map((c) => A.on[c] && a[c].t.has.includes('noShields'));
        for (let i = 0; i < exports.PLACES; i++)
            if (A.on[i])
                for (let j = 0; j < exports.PLACES; j++)
                    if (D.on[j])
                        m[i * exports.PLACES + j] = through(a[i].t, A.given[i], d[j].t, D.thin[j], j < exports.COLUMNS && breaks[j], rules);
        return m;
    });
    const aim = [new Float64Array(exports.PLACES * exports.PLACES), new Float64Array(exports.PLACES * exports.PLACES)], power = [new Float64Array(exports.PLACES), new Float64Array(exports.PLACES)];
    /** Whom every stack goes for, until the next one falls. */
    const target = () => {
        for (let s = 0; s < 2; s++) {
            const a = armies[s], there = now[1 - s], w = aim[s];
            w.fill(0);
            for (let i = 0; i < exports.PLACES; i++) {
                if (now[s][i] <= 0)
                    continue;
                const t = a[i].t, far = t.has.includes('farFirst'), ranged = !!t.ranged || far;
                let sum = 0;
                for (let j = 0; j < exports.PLACES; j++) {
                    if (there[j] <= 0)
                        continue;
                    const back = j >= exports.COLUMNS, covered = back && there[j - exports.COLUMNS] > 0;
                    if (covered && !ranged)
                        continue; // the front row is in the way
                    const away = Math.abs(col(i) - col(j)) + (far ? (back ? 0 : 3) : back ? 1 : 0);
                    sum += w[i * exports.PLACES + j] = Math.exp(-(ranged ? rules.far : rules.near) * away);
                }
                if (!sum)
                    for (let j = 0; j < exports.PLACES; j++)
                        if (there[j] > 0)
                            sum += w[i * exports.PLACES + j] = 1;
                for (let j = 0; j < exports.PLACES; j++)
                    w[i * exports.PLACES + j] /= sum;
            }
        }
    };
    const alive = (s) => { let n = 0; for (const x of now[s])
        n += x; return n; }, start = [alive(0), alive(1)];
    target();
    const hurt = [new Float64Array(exports.PLACES), new Float64Array(exports.PLACES)], slow = [new Float64Array(exports.PLACES), new Float64Array(exports.PLACES)];
    let ends = -1;
    for (let turn = 0; turn < TURNS && ends < 0; turn++) {
        for (let s = 0; s < 2; s++) {
            slow[s].fill(0);
            hurt[s].fill(0);
        }
        for (let s = 0; s < 2; s++)
            for (let i = 0; i < exports.PLACES; i++) {
                if (now[s][i] <= 0) {
                    power[s][i] = 0;
                    continue;
                }
                const x = armies[s][i], share = now[s][i] / full[s][i], n = x.n * share ** rules.fall;
                power[s][i] = n;
                const close = x.t.has.includes('dazesClose'), far = x.t.has.includes('dazesFar');
                if (close || far)
                    for (let j = 0; j < exports.PLACES; j++) {
                        const y = armies[1 - s][j];
                        if (!y || now[1 - s][j] <= 0 || y.t.has.includes('noDaze') || (far ? j < exports.COLUMNS && now[1 - s].some((l, k) => k >= exports.COLUMNS && l > 0) : j >= exports.COLUMNS && now[1 - s][j - exports.COLUMNS] > 0))
                            continue;
                        slow[1 - s][j] += rules.daze * Math.min(1, 4 * n / Math.max(1, y.n)) / (1 + Math.abs(col(i) - col(j)));
                    }
            }
        for (let s = 0; s < 2; s++)
            for (let i = 0; i < exports.PLACES; i++) {
                let n = power[s][i];
                if (!n)
                    continue;
                const x = armies[s][i], t = x.t, melee = !t.ranged && !t.has.includes('farFirst');
                if (melee) {
                    if (turn < rules.approach)
                        continue;
                    n = Math.min(n, rules.wide * Math.max(1, x.n / rules.crowd) / (t.kinds.includes('Gargantuan') ? 2.5 : 1));
                    if (i >= exports.COLUMNS && now[s][i - exports.COLUMNS] > 0 && !t.has.includes('shortThrow'))
                        n *= rules.behind;
                }
                const out = n * sides[s].hit[i] * (1 - Math.min(0.85, slow[s][i]));
                for (let j = 0, k = i * exports.PLACES; j < exports.PLACES; j++, k++) {
                    const w = aim[s][k];
                    if (w)
                        hurt[1 - s][j] += out * w * pass[s][k];
                }
                if (HEALERS.has(t.id))
                    for (let j = 0; j < exports.PLACES; j++)
                        if (beside(i, j) && now[s][j] > 0)
                            hurt[s][j] -= Math.min(out * rules.heal, full[s][j] - now[s][j]);
            }
        let fell = false;
        for (let s = 0; s < 2; s++)
            for (let i = 0; i < exports.PLACES; i++)
                if (now[s][i] > 0) {
                    now[s][i] -= hurt[s][i];
                    if (now[s][i] <= full[s][i] * 0.004) {
                        now[s][i] = 0;
                        fell = true;
                    }
                }
        if (fell) {
            if (!alive(0) || !alive(1))
                ends = turn;
            else
                target();
        }
    }
    const left = start[0] ? alive(0) / start[0] : 0, enemyLeft = start[1] ? alive(1) / start[1] : 0, lost = (s) => Array.from(full[s], (f, i) => (f ? 1 - now[s][i] / f : 0));
    return { win: enemyLeft === 0 && left > 0, lost: lost(0), enemyLost: lost(1), left, enemyLeft };
}
/** The same numbers every time: a plan may not change because the key was pressed twice. */
function random(seed) {
    let a = seed >>> 0;
    return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
/** Different guesses, spread over everything that is plausible. */
function guesses(count, seed) {
    return Array.from({ length: count }, (_, k) => {
        const r = random(seed * 7919 + k * 104729), from = (a, b) => a + r() * (b - a), own = Math.floor(r() * 1e9), known = new Map();
        const pace = (id) => { let p = known.get(id); if (p === undefined) {
            let h = own;
            for (const c of id)
                h = Math.imul(h ^ c.charCodeAt(0), 16777619);
            const q = random(h);
            p = Math.exp(0.28 * Math.sqrt(-2 * Math.log(1 - q() * 0.98)) * Math.cos(2 * Math.PI * q()));
            known.set(id, p);
        } return p; };
        return { pace, approach: from(1, 5), wide: from(20, 110), behind: from(0, 0.7), near: from(0.6, 2.4), far: from(0.2, 1.4), daze: from(0.12, 0.6), given: from(0.15, 0.6), heal: from(0.2, 1.5), fall: from(0.55, 1), crowd: from(60, 160) };
    });
}

})(modules['./fight.ts'],k=>modules[k]);
// army/plan
modules['./plan.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.chanceOf = chanceOf;
exports.planArmy = planArmy;
const fight_ts_1 = require("./fight.ts");
const SEARCH = (0, fight_ts_1.guesses)(14, 1), QUICK = SEARCH.slice(0, 6), PROOF = (0, fight_ts_1.guesses)(160, 2), SURE = 0.9;
/** Troops that are worth more than their own Power because of what they do for the others. */
const HELPS = new Set(['endurance', 'inspires', 'invigorates', 'siphons', 'givesFire', 'givesLightning', 'dazesClose', 'dazesFar', 'frontIntangible', 'noShields']);
/** What calling someone up from the reserve has to bring: a little more winning, or a few losses less. Nobody should have to move troops around for nothing. */
const CALL_UP = 0.03;
/** With a full reserve only these many are tried: the strongest ones, and some of the helpers. */
const POOL = { strong: 12, help: 5 };
const powerOf = (s) => (s ? s.n * s.t.p : 0);
/** What it costs to lose a soldier: nothing if the game gives it back. */
const cost = (s) => (s && !s.t.has.includes('stays') && !s.t.has.includes('leaves') ? powerOf(s) : 0);
function chanceOf(army, enemy, rules = PROOF) {
    const each = Array(fight_ts_1.PLACES).fill(0), all = army.reduce((a, s) => a + cost(s), 0) || 1;
    let wins = 0, lost = 0;
    const games = rules.map((r) => (0, fight_ts_1.fight)(army, enemy, r)), won = games.filter((g) => g.win), count = won.length ? won : games;
    for (const g of count)
        g.lost.forEach((l, i) => { each[i] += l / count.length; lost += l * cost(army[i] ?? null) / all / count.length; });
    wins = won.length / games.length;
    return { win: wins, lost, each };
}
/**
 * The game draws a sword on the empty places of row I and a bow on those of row II. What the guesses can't know (shooters that step back, melee troops that
 * get stuck behind others) speaks for that too, so another order has to be clearly better.
 */
const ODD_FRONT = 0.09, ODD_BACK = 0.025;
/** A siege weapon that falls loses the siege: of two orders that are nearly as good, the one with the sturdier troop in front of it counts more. */
const GUARD = 0.06;
const guard = (a, closed) => { if (closed === null || closed < fight_ts_1.COLUMNS)
    return 0; const body = (s) => (s && !s.t.ranged ? s.n * s.t.l : 0), most = Math.max(...a.map(body)); return most ? GUARD * (1 - body(a[closed - fight_ts_1.COLUMNS]) / most) : 0; };
const odd = (a) => a.reduce((n, s, i) => n + (!s ? 0 : i < fight_ts_1.COLUMNS ? (s.t.ranged || s.t.has.includes('farFirst') ? ODD_FRONT : 0) : s.t.ranged || s.t.has.includes('farFirst') || s.t.has.includes('shortThrow') ? 0 : ODD_BACK), 0);
/** One number for the search. A lost battle still counts by how much of the enemy fell: that is what the player has to do alone. */
function worth(army, enemy, rules, closed) {
    const all = army.reduce((a, s) => a + cost(s), 0) || 1;
    let v = 0;
    for (const r of rules) {
        const g = (0, fight_ts_1.fight)(army, enemy, r);
        v += g.win ? 1 + 0.6 * (1 - g.lost.reduce((a, l, i) => a + l * cost(army[i] ?? null), 0) / all) : 0.5 * (1 - g.enemyLeft);
    }
    return v / rules.length - odd(army) - guard(army, closed);
}
/** How much of the same army would do. */
function needed(army, enemy) {
    const some = PROOF.slice(0, 50), wins = (k) => chanceOf(army.map((s) => s && { t: s.t, n: s.n * k }), enemy, some).win >= SURE;
    let low = 1, high = 4;
    if (!wins(high))
        return null;
    for (let i = 0; i < 6; i++) {
        const mid = (low + high) / 2;
        if (wins(mid))
            high = mid;
        else
            low = mid;
    }
    return high;
}
/** stacks: what may be sent, in the order it was read; at most eight of them are used, one less with a siege weapon. enemy: as it stands on the battlefield. there: how many of the stacks, from the first one on, are in the army already; the others wait in the reserve. closed: the place the siege weapon takes; nobody is put there. */
function planArmy(stacks, enemy, there = stacks.length, closed = null) {
    const open = (row) => Array.from({ length: fight_ts_1.COLUMNS }, (_, c) => c).filter((c) => row * fight_ts_1.COLUMNS + c !== closed), seats = open(0).length + open(1).length;
    let played = 0, rules = stacks.length > fight_ts_1.PLACES ? QUICK : SEARCH;
    const ranked = stacks.map((_, i) => i).sort((a, b) => powerOf(stacks[b]) - powerOf(stacks[a])), help = ranked.filter((i) => stacks[i].t.has.some((x) => HELPS.has(x)));
    const pool = stacks.length > POOL.strong + POOL.help ? [...new Set([...ranked.slice(0, POOL.strong), ...help.slice(0, POOL.help)])] : ranked;
    const known = new Map(), at = (p) => p.map((i) => (i === null ? null : stacks[i]));
    const score = (p) => { const a = at(p), calls = p.filter((i) => i !== null && i >= there).length, key = `${a.map((s) => (s ? `${s.t.id}*${s.n}` : '')).join()} ${calls}`; let v = known.get(key); if (v === undefined) {
        v = worth(a, enemy, rules, closed) - calls * CALL_UP;
        played += rules.length;
        known.set(key, v);
    } return v; };
    // Where to start: strong bodies in front, shooters and helpers behind; then the same with other columns
    const strong = ranked.slice(0, seats), body = (i) => (stacks[i].t.ranged ? 0 : 1e6) + stacks[i].n * stacks[i].t.l;
    const line = [...strong].sort((a, b) => body(b) - body(a)), front = line.slice(0, Math.min(open(0).length, Math.max(Math.ceil(line.length / 2), line.length - open(1).length, line.filter((i) => !stacks[i].t.ranged).length))), back = line.slice(front.length);
    const fill = (l, turn, row) => { const r = Array(fight_ts_1.COLUMNS).fill(null), at = open(row); l.forEach((i, k) => { r[at[(k + turn) % at.length]] = i; }); return r; };
    const starts = [[0, 0], [1, 2], [2, 1], [3, 3]].map(([a, b]) => [...fill(front, a, 0), ...fill(back, b, 1)]);
    const used = (p) => new Set(p.filter((i) => i !== null));
    /** Swaps two places, or takes someone from the reserve, as long as that helps. */
    const climb = (s, reserve) => {
        let p = s, v = score(p);
        for (let better = true; better;) {
            better = false;
            let q = p, w = v;
            for (let i = 0; i < fight_ts_1.PLACES; i++)
                for (let j = i + 1; j < fight_ts_1.PLACES; j++) {
                    if (p[i] === p[j] || i === closed || j === closed)
                        continue;
                    const n = [...p];
                    n[i] = p[j];
                    n[j] = p[i];
                    const x = score(n);
                    if (x > w + 1e-9) {
                        w = x;
                        q = n;
                    }
                }
            // Troops that wait in reserve: each of them in every place
            if (reserve) {
                const here = used(p);
                for (const k of pool)
                    if (!here.has(k))
                        for (let i = 0; i < fight_ts_1.PLACES; i++) {
                            if (i === closed)
                                continue;
                            const n = [...p];
                            n[i] = k;
                            const x = score(n);
                            if (x > w + 1e-9) {
                                w = x;
                                q = n;
                            }
                        }
            }
            if (q !== p) {
                p = q;
                v = w;
                better = true;
            }
        }
        return { p, v };
    };
    // The army as it is, in the order it was read: with a good army nothing has to change
    if (there < stacks.length && there >= Math.min(fight_ts_1.PLACES, stacks.length))
        starts.unshift(Array.from({ length: fight_ts_1.PLACES }, (_, i) => (i < there && i !== closed ? i : null)));
    let best = { p: starts[0], v: -Infinity };
    for (const s of stacks.length > fight_ts_1.PLACES ? starts.slice(0, 2) : starts) {
        const r = climb(s, stacks.length > seats);
        if (r.v > best.v)
            best = r;
    }
    // Who comes along was found with few guesses; where they stand is settled with all of them
    if (rules !== SEARCH) {
        rules = SEARCH;
        known.clear();
        best = climb(best.p, false);
    }
    const army = at(best.p), chance = chanceOf(army, enemy);
    const first = enemy.flatMap((e, i) => { if (!e)
        return []; const c = chanceOf(army, enemy.map((x, k) => (k === i ? null : x)), SEARCH.concat(PROOF.slice(0, 26))); return [{ at: i, win: c.win, lost: c.lost }]; }).sort((a, b) => b.win - a.win || a.lost - b.lost);
    return { army, from: best.p, chance, first, need: chance.win < SURE ? needed(army, enemy) : null, played: played + PROOF.length + first.length * 40 };
}

})(modules['./plan.ts'],k=>modules[k]);
const battle=modules['./plan.ts'].planArmy;
// temple/board
modules['./board.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.gap = exports.linked = exports.FRESH = exports.isOpen = exports.NEAR = exports.placeName = exports.at = exports.rowOf = exports.colOf = exports.ALL = exports.OUT = exports.IN = exports.PLACES = exports.SIZE = exports.SIDES = void 0;
exports.read = read;
exports.moreOf = moreOf;
exports.fits = fits;
exports.gaps = gaps;
/** From a place to its neighbours. On the screen: up right, down right, down left, up left. */
exports.SIDES = [-9, 1, 9, -1];
exports.SIZE = 9, exports.PLACES = 81, exports.IN = 76, exports.OUT = 4;
exports.ALL = Array.from({ length: exports.PLACES }, (_, i) => i);
const colOf = (i) => i % exports.SIZE, rowOf = (i) => Math.floor(i / exports.SIZE);
exports.colOf = colOf, exports.rowOf = rowOf;
const at = (s) => s.charCodeAt(0) - 65 + exports.SIZE * (Number(s[1]) - 1);
exports.at = at;
const placeName = (i) => 'ABCDEFGHI'[(0, exports.colOf)(i)] + ((0, exports.rowOf)(i) + 1);
exports.placeName = placeName;
exports.NEAR = exports.ALL.map((i) => [i >= exports.SIZE ? i - exports.SIZE : -1, (0, exports.colOf)(i) < exports.SIZE - 1 ? i + 1 : -1, i < exports.PLACES - exports.SIZE ? i + exports.SIZE : -1, (0, exports.colOf)(i) ? i - 1 : -1].filter((j) => j >= 0));
/** Is the road at i open towards its neighbour j? Yes, if nobody knows. */
const isOpen = (exits, i, j) => { const e = exits[i]; return e === undefined || !!(e >> exports.SIDES.indexOf((j - i)) & 1); };
exports.isOpen = isOpen;
/** A new temple: only the first step behind the way in. */
exports.FRESH = exports.ALL.map((i) => (i === exports.IN ? 'path' : null));
const fitsBeside = (a, b) => !!a.by[b] || !!a.turns[b] || a.beside.includes(b);
/** Do two neighbours hang together? */
const linked = (rooms, a, b) => a === 'path' || b === 'path' || !!rooms[a].free || !!rooms[b].free || fitsBeside(rooms[a], b) || fitsBeside(rooms[b], a);
exports.linked = linked;
/** How many tiers the neighbours add. Where the game lists three of a kind, the second and the third raise it (poe2wiki: two for tier II, three for tier III). */
function raised(r, count) {
    let n = 0, group = 0;
    for (const [k, most] of Object.entries(r.by))
        if (most > 2)
            group += count(k);
        else
            n += Math.min(most, count(k));
    return n + Math.max(0, Math.min(3, group) - 1);
}
/** Neighbours and power raise a room to III, only a medallion or something like it to IV. */
const MOST = 3;
function read(rooms, board, more = {}, exits = {}, open = null) {
    /** Two roads side by side with a wall on both sides. */
    const isWalled = (i, j) => board[i] === 'path' && board[j] === 'path' && !(0, exports.isOpen)(exits, i, j) && !(0, exports.isOpen)(exits, j, i);
    const kind = board.map((k, i) => { const to = k && rooms[k].turns; if (!to)
        return k; const by = exports.NEAR[i].find((j) => board[j] && to[board[j]]); return by === undefined ? k : to[board[by]]; });
    const adj = board.map((k, i) => (k ? exports.NEAR[i].filter((j) => board[j] && !isWalled(i, j) && ((0, exports.linked)(rooms, k, board[j]) || (0, exports.linked)(rooms, kind[i], kind[j]))) : []));
    const inside = new Set(board[exports.IN] ? [exports.IN] : []);
    for (const i of inside)
        for (const j of adj[i])
            inside.add(j);
    const plain = (i) => 1 + raised(rooms[kind[i]], (k) => exports.NEAR[i].filter((j) => kind[j] === k).length);
    const tierOf = (i, extra) => { const k = kind[i]; return !k ? 0 : rooms[k].one || k === 'path' ? 1 : Math.max(1, Math.min(4, Math.min(MOST, plain(i) + extra) + (more[i] ?? 0))); };
    const tier = exports.ALL.map((i) => tierOf(i, 0)), power = new Array(exports.PLACES).fill(0), lit = new Set();
    // A Generator reaches over Paths only; the last step may be a room
    for (const i of exports.ALL) {
        if (kind[i] !== 'generator' || !inside.has(i))
            continue;
        const far = new Map([[i, 0]]), reach = rooms.generator.fx[tier[i] - 1] ?? 3;
        for (const [j, d] of far)
            if (d < reach && (j === i || board[j] === 'path'))
                for (const x of exports.NEAR[j])
                    if (!far.has(x) && (j !== i || board[x] === 'path'))
                        far.set(x, d + 1);
        far.delete(i);
        for (const j of far.keys()) {
            lit.add(j);
            if (kind[j] && rooms[kind[j]].power)
                power[j]++;
        }
    }
    for (const i of exports.ALL)
        if (power[i])
            tier[i] = tierOf(i, Math.min(rooms[kind[i]].power, power[i]));
    return { rooms, board, more, exits, kind, adj, inside, tier, lit, open };
}
/** The game says at which tier a room is: what of it doesn't come from the neighbours. seen: place -> tier. */
function moreOf(rooms, board, seen, exits = {}) {
    let more = {};
    // A Generator that stands higher reaches further, which raises others
    for (let n = 0; n < 4; n++) {
        const v = read(rooms, board, more, exits), next = { ...more };
        let same = true;
        for (const i of exports.ALL) {
            const k = v.kind[i], t = seen[i];
            if (!k || !t || k === 'path' || rooms[k].one || v.tier[i] === t)
                continue;
            same = false;
            next[i] = (more[i] ?? 0) + t - v.tier[i];
        }
        if (same)
            break;
        more = next;
    }
    return more;
}
/** May this card go there, as far as the rules are known? exits: the open sides of a Path, if they are known. */
function fits(v, i, k, exits) {
    const { rooms, board } = v;
    if (board[i] || (rooms[k].once && board.includes(k)))
        return false;
    if (rooms[k].free)
        return true; // the game offers a few places only, other ones each time: see View.open
    // A Path goes only next to a Path, and an open side of its own has to face it. Whether that one is open there too doesn't matter
    if (k === 'path')
        return i === exports.IN || exports.NEAR[i].some((j) => board[j] === 'path' && v.inside.has(j) && (0, exports.isOpen)(exits === undefined ? {} : { [i]: exits }, i, j));
    return i === exports.IN || exports.NEAR[i].some((j) => v.inside.has(j) && !rooms[board[j]].free && ((0, exports.linked)(rooms, k, board[j]) || (0, exports.linked)(rooms, k, v.kind[j])) && (k !== 'golem' || board[j] !== 'smithy' || !exports.NEAR[j].some((x) => board[x] === 'golem')));
}
const known = new WeakMap();
/** Place -> how many places still have to be filled until it hangs on the way in, itself included if it is empty. 0: it does. Infinity: there is no way. */
function gaps(v) {
    const had = known.get(v);
    if (had)
        return had;
    const far = new Array(exports.PLACES).fill(Infinity), todo = [];
    for (const i of v.inside) {
        far[i] = 0;
        if (v.board[i] === 'path')
            todo.push(i);
    } // a way is made of Paths, and those go only next to a Path
    if (!v.board[exports.IN]) {
        todo.push(exports.IN);
        far[exports.IN] = 1;
    }
    for (let n = 0; n < todo.length; n++) {
        const i = todo[n];
        for (const j of exports.NEAR[i]) {
            const d = far[i] + (v.board[j] ? 0 : 1);
            if (d < far[j]) {
                far[j] = d;
                if (!v.board[j])
                    todo.push(j);
            }
        }
    }
    known.set(v, far);
    return far;
}
const gap = (v, to) => gaps(v)[to];
exports.gap = gap;

})(modules['./board.ts'],k=>modules[k]);
// temple/rooms
modules['./rooms.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.shortOf = exports.nameOf = exports.TIERS = exports.ASIDE = exports.isVault = exports.KINDS = void 0;
exports.roomsOf = roomsOf;
exports.saysOf = saysOf;
const lang_ts_1 = require("../lang.ts");
const room = (id, n, more = {}) => ({ id, n, names: [], fx: [], by: {}, beside: [], turns: {}, power: 0, ...more }), card = true, one = true, free = true;
const biome = (id, b) => { const n = `Terraforming Research: ${b}`; return room(id, n, { one, free, names: [n], biome: b }); };
const BUILT = {
    path: room('path', 'Path', { card, names: ['Path'] }),
    garrison: room('garrison', 'Garrison', { card, names: ['Guardhouse', 'Barracks', 'Hall of War', 'Warrior Assembly'], fx: [8, 12, 16, 20], by: { commander: 1, armoury: 1 }, turns: { synthflesh: 'transcendent', spymaster: 'legion' } }),
    commander: room('commander', 'Commander', { card, names: ["Commander's Chamber", "Commander's Hall", "Commander's Headquarters", "Commander's Station"], fx: [10, 25, 35, 40], by: { garrison: 3, transcendent: 3 }, beside: ['legion'] }),
    armoury: room('armoury', 'Armoury', { card, names: ['Depot', 'Arsenal', 'Gallery', 'Royal Reserves'], fx: [10, 25, 35, 40], by: { smithy: 1, alchemy: 1 } }),
    smithy: room('smithy', 'Smithy', { card, names: ['Bronzeworks', 'Chamber of Iron', 'Golden Forge', 'Immaculate Forge'], fx: [15, 30, 45, 50], by: { golem: 1 }, power: 1 }),
    golem: room('golem', 'Golem Works', { card, names: ['Workshop', 'Automaton Lab', 'Stone Legion', 'Precision of Science'], fx: [8, 15, 22, 25], power: 2 }),
    generator: room('generator', 'Generator', { card, names: ['Dynamo', 'Shrine of Empowerment', 'Solar Nexus', 'Infinite Horizon'], fx: [3, 4, 5, 5], gives: [10, 25, 35, 40], by: { thaumaturge: 1, sacrificial: 1 } }),
    thaumaturge: room('thaumaturge', 'Thaumaturge', { card, names: ["Thaumaturge's Laboratory", "Thaumaturge's Cuttery", "Thaumaturge's Cathedral", "Thaumaturge's Culmination"], fx: [8, 15, 22, 25], by: { sacrificial: 1 }, like: 'Crystallised Corruption' }),
    alchemy: room('alchemy', 'Alchemy Lab', { card, names: ['Chamber of Souls', 'Core Machinarium', 'Grand Phylactory', 'Decorous Phylactory'], fx: [10, 25, 35, 40], by: { thaumaturge: 2 }, like: 'Core Destabiliser' }),
    corruption: room('corruption', 'Corruption Chamber', { card, names: ['Crimson Hall', 'Catalyst of Corruption', 'Locus of Corruption', 'Rapture of Corruption'], fx: [10, 25, 35, 40], by: { thaumaturge: 1, sacrificial: 1 }, like: "Architect's Orb" }),
    sacrificial: room('sacrificial', 'Sacrificial Chamber', { card, once: true, names: ['Altar of Sacrifice', 'Hall of Offerings', 'Apex of Oblation', 'Empyrean of Blood'], fx: [15, 30, 45, 50], like: 'Vaal Cultivation Orb' }),
    spymaster: room('spymaster', 'Spymaster', { card, names: ["Spymaster's Study", 'Hall of Shadows', 'Omnipresent Panopticon', 'Espionage Core'], fx: [8, 15, 22, 25] }),
    synthflesh: room('synthflesh', 'Synthflesh Lab', { card, names: ['Prosthetic Research', 'Synthflesh Sanctum', 'Crucible of Transcendence', 'Supremacy of Function'], fx: [10, 20, 30, 35], by: { surgeon: 1 }, power: 1 }),
    surgeon: room('surgeon', 'Flesh Surgeon', { card, names: ["Surgeon's Ward", "Surgeon's Theatre", "Surgeon's Symphony", 'Surgical Glory'], fx: [10, 20, 30, 35], by: { synthflesh: 1 } }),
    vault: room('vault', 'Treasure Vault', { card, one, names: ['Sealed Vault'], fx: [25] }),
    legion: room('legion', 'Legion Barracks', { names: ["Viper's Loyals", "Viper's Loyals", 'Elite Legion', 'Unmatched Legionnaires'], fx: [25, 25, 35, 40], by: { armoury: 1, spymaster: 1 }, turns: { synthflesh: 'transcendent' } }),
    transcendent: room('transcendent', 'Transcendent Barracks', { names: ['Steelflesh Quarters', 'Steelflesh Quarters', 'Collective Legion', 'Chamber of the Perfected'], fx: [25, 25, 35, 40], by: { synthflesh: 1 }, power: 1 }),
    architect: room('architect', "Architect's Chamber", { one, free, names: ["Architect's Chamber"] }),
    key: room('key', 'Royal Access Chamber', { one, free, names: ['Royal Access Chamber'] }),
    currency: room('currency', 'Currency Vault', { one, free, names: ["Kishara's Vault"] }),
    gem: room('gem', 'Lineage Gems Vault', { one, free, names: ['Vault of Reverence'] }),
    augment: room('augment', 'Augments Vault', { one, free, names: ["Jiquani's Vault"] }),
    tablet: room('tablet', 'Tablets Vault', { one, free, names: ['Tablet Research Vault'] }),
    unique: room('unique', 'Uniques Vault', { one, free, names: ['Ancient Reliquary Vault'] }),
    extract: room('extract', 'Extraction Chamber', { one, free, names: ['Extraction Chamber'] }),
    water: biome('water', 'Water'), mountain: biome('mountain', 'Mountain'), grass: biome('grass', 'Grass'), forest: biome('forest', 'Forest'), swamp: biome('swamp', 'Swamp'), desert: biome('desert', 'Desert'),
    reward: room('reward', (0, lang_ts_1.T)('Reward room', 'Ödül odası'), { one, free }),
};
/** How PoE2DB calls a kind -> its id here. */
exports.KINDS = new Map(Object.values(BUILT).filter((r) => r.id !== 'reward').map((r) => [r.n, r.id]));
/** The rooms from the Architect's console, apart from the Royal Access Chamber: what is in them is taken once. */
const isVault = (r) => !!r.free && r.id !== 'architect' && r.id !== 'key';
exports.isVault = isVault;
/** Rooms on the page that need nothing here: the way in, Atziri's own room, the terraforming rooms (by hand above, one for each kind of area), and what the console does to a room that stands already. */
exports.ASIDE = ['Entrance', "Atziri's Chamber", 'Terraforming Research', 'Sacrifice a Room to Upgrade Sacrificial Chamber'];
/** The rooms with what the data says about them now. */
function roomsOf(list) {
    if (!list?.length)
        return BUILT;
    const out = { ...BUILT };
    for (const k of list) {
        const id = exports.KINDS.get(k.n);
        if (!id || out[id].one || id === 'path')
            continue;
        const ids = (l) => (l ?? []).flatMap(([n, v]) => { const x = exports.KINDS.get(n); return x ? [[x, v]] : []; }), was = out[id], first = k.names.find(Boolean) ?? was.names[0], least = k.fx.find((x) => x !== null) ?? null;
        out[id] = { ...was, names: was.names.map((n, i) => k.names[i] ?? (i ? n : first)), power: k.gen ?? 0, by: Object.fromEntries(ids(k.by)), turns: Object.fromEntries(ids(k.turns).flatMap(([x, v]) => { const to = exports.KINDS.get(v); return to ? [[x, to]] : []; })),
            // How far a Generator reaches isn't on the page: its number there is what it adds to the temple
            ...(least === null ? {} : { [id === 'generator' ? 'gives' : 'fx']: was.fx.map((_, i) => k.fx[i] ?? least) }) };
    }
    return out;
}
exports.TIERS = ['', 'I', 'II', 'III', 'IV'];
/** The name for people: the kind of a room, or what the card of a vault says. */
const nameOf = (r) => ((r.one && r.names[0]) || r.n);
exports.nameOf = nameOf;
/** The same for a small button. */
const shortOf = (r) => (r.biome ? `Terraforming: ${r.biome}` : r.names[0] || r.n);
exports.shortOf = shortOf;
/** What a room does at this tier. */
function saysOf(r, tier) {
    if (r.biome)
        return (0, lang_ts_1.T)(`The temple also counts as a ${r.biome} Area`, `Tapınak aynı zamanda ${r.biome} Area sayılır`);
    switch (r.id) {
        case 'currency': return (0, lang_ts_1.T)('Rare chests with currency inside', 'İçinde currency veren rare sandıklar var');
        case 'gem': return (0, lang_ts_1.T)('A Lineage Support Gem inside', 'İçinde bir Lineage Support Gem var');
        case 'augment': return (0, lang_ts_1.T)('Runes inside', "İçinde Rune'lar var");
        case 'tablet': return (0, lang_ts_1.T)('The device inside corrupts a Tablet', "İçindeki cihaz bir Tablet'i corrupt eder");
        case 'unique': return (0, lang_ts_1.T)('A Unique inside', 'İçinde bir Unique var');
        case 'extract': return (0, lang_ts_1.T)('Destroys an item and gives back what was socketed in it', 'Itemi yok eder, içine takılanları geri verir');
    }
    const v = r.fx[Math.max(1, tier) - 1];
    if (v === undefined)
        return '';
    switch (r.id) {
        case 'garrison': return (0, lang_ts_1.T)(`${v}% more monster packs`, `%${v} daha fazla monster pack`);
        case 'commander': return (0, lang_ts_1.T)(`rare monsters ${v}% more effective`, `rare monster'lar %${v} daha etkili`);
        case 'armoury': return (0, lang_ts_1.T)(`humanoid monsters ${v}% more effective`, `humanoid monster'lar %${v} daha etkili`);
        case 'smithy': return (0, lang_ts_1.T)(`${v}% more rarity in chests`, `sandıklarda %${v} daha fazla rarity`);
        case 'golem': return (0, lang_ts_1.T)(`Garrison, Commander, Armoury, Smithy and Legion rooms give ${v}% more`, `Garrison, Commander, Armoury, Smithy ve Legion odaları %${v} fazla verir`);
        case 'spymaster': return (0, lang_ts_1.T)(`Generators, Synthflesh, Flesh Surgeon, Transcendent and Alchemy rooms give ${v}% more`, `Generator, Synthflesh, Flesh Surgeon, Transcendent ve Alchemy odaları %${v} fazla verir`);
        case 'thaumaturge': return (0, lang_ts_1.T)(`Corruption and Sacrificial Chambers and Sealed Vaults give ${v}% more`, `Corruption Chamber, Sacrificial Chamber ve Sealed Vault %${v} fazla verir`);
        case 'generator': return (0, lang_ts_1.T)(`Power reaches ${v} places far`, `Elektrik ${v} kare uzağa gider`);
        case 'alchemy': return (0, lang_ts_1.T)(`${v}% more rarity from monsters`, `monster'lardan %${v} daha fazla rarity`);
        case 'corruption': return (0, lang_ts_1.T)(`${v}% more chance for extra mods on rare monsters`, `rare monster'larda %${v} ek mod şansı`);
        case 'sacrificial': return (0, lang_ts_1.T)(`${v}% more rare chests`, `%${v} daha fazla rare sandık`);
        case 'synthflesh': return (0, lang_ts_1.T)(`${v}% more experience`, `%${v} daha fazla experience`);
        case 'surgeon': return (0, lang_ts_1.T)(`unique monsters ${v}% more effective`, `unique monster'lar %${v} daha etkili`);
        case 'vault': return (0, lang_ts_1.T)(`${v}% more rarity from monsters, with chests inside`, `monster'lardan %${v} daha fazla rarity, içinde sandıklar var`);
        case 'legion': return (0, lang_ts_1.T)(`${v}% more rare packs`, `%${v} daha fazla rare pack`);
        case 'transcendent': return (0, lang_ts_1.T)(`${v}% more magic packs`, `%${v} daha fazla magic pack`);
        default: return '';
    }
}

})(modules['./rooms.ts'],k=>modules[k]);
// temple/plan
modules['./plan.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.aims = aims;
exports.effect = effect;
exports.places = places;
exports.plan = plan;
const board_ts_1 = require("./board.ts");
const rooms_ts_1 = require("./rooms.ts");
/** Where the way has to go, the next one first. With the Royal Access Chamber laid it is that and Atziri, without it the Architect who gives it. */
function aims(v, goal = 'rush') {
    if (goal === 'vaults')
        return board_ts_1.ALL.flatMap((i) => { const k = v.board[i]; return k && (0, rooms_ts_1.isVault)(v.rooms[k]) && !v.rooms[k].biome ? [{ cell: i, what: 'vault', k }] : []; }).sort((a, b) => (0, board_ts_1.gap)(v, a.cell) - (0, board_ts_1.gap)(v, b.cell));
    const key = v.board.indexOf('key'), boss = v.board.indexOf('architect'), end = { cell: board_ts_1.OUT, what: 'atziri' };
    return key >= 0 ? [{ cell: key, what: 'key' }, end] : boss >= 0 ? [{ cell: boss, what: 'architect' }, end] : [end];
}
/** What a room is worth at tier III while no price is known, only to put them in order; and how much an effect alone counts. */
const ROUGH = { corruption: 300, sacrificial: 250, alchemy: 200, thaumaturge: 150, smithy: 150 }, SMALL = [1, 3, 7, 9];
const SMITHY = { smithy: [20, 80, 260, 280], golem: [10, 25, 40, 45], generator: [15, 25, 35, 35] };
function worthOf(v, i, goal, price) {
    const k = v.kind[i], t = v.tier[i];
    if (!k || k === 'path' || v.rooms[k].one)
        return 0;
    if (goal === 'smithy')
        return (SMITHY[k] ?? SMALL)[t - 1];
    const like = v.rooms[k].like, p = (like && price(like)) || (ROUGH[k] ?? 0);
    return SMALL[t - 1] + (t >= 3 ? p : t === 2 ? p * 0.12 : 0);
}
const total = (v, goal, price) => { let s = 0; for (const i of v.inside)
    s += worthOf(v, i, goal, price); return s; };
/** There are fewer places than rooms on the console: which vault goes first, as guides put them. */
const FIRST = { gem: 5, currency: 4, unique: 3, augment: 2, tablet: 1 };
const turn = (v, k, goal) => (k === 'key' ? (goal === 'rush' ? 9 : -0.5) : v.rooms[k].biome ? -1 : FIRST[k] ?? 0);
const steps = (a, b) => (a === b ? 0 : Math.max(-9, Math.min(9, a - b))), apart = (a, b) => Math.abs((0, board_ts_1.colOf)(a) - (0, board_ts_1.colOf)(b)) + Math.abs((0, board_ts_1.rowOf)(a) - (0, board_ts_1.rowOf)(b));
/** What putting k on i does. rest: the other cards in the hand; exits: the open sides of a Path, if they are known. */
function effect(v, i, k, rest, goal, price, exits) {
    const b = [...v.board];
    b[i] = k;
    const w = (0, board_ts_1.read)(v.rooms, b, v.more, exits === undefined ? v.exits : { ...v.exits, [i]: exits }, v.open), ups = [], gains = [], costs = [];
    for (const j of board_ts_1.ALL)
        if (j !== i && v.board[j] && (w.tier[j] > v.tier[j] || w.kind[j] !== v.kind[j]))
            ups.push({ i: j, was: v.kind[j], k: w.kind[j], from: v.tier[j], to: w.tier[j] });
    const out = (score) => ({ i, k, after: w, own: w.tier[i], ups, gains, costs, score });
    if (k === 'key') {
        const far = Math.min(99, ...board_ts_1.NEAR[i].filter((j) => v.board[j] === 'path' && v.inside.has(j)).map((j) => apart(j, board_ts_1.OUT)));
        if (far < 99)
            gains.push({ t: 'keyroad' });
        else
            costs.push({ t: 'keyfar', left: (0, board_ts_1.gap)(v, i) - 1 });
        if (far < 3)
            gains.push({ t: 'keynear' });
        // Without it there is no Atziri: for her it goes before every vault
        return out((goal === 'rush' ? 300 : 0) + (far < 99 ? 100 - far * 10 : -apart(i, board_ts_1.OUT) - Math.min(20, (0, board_ts_1.gap)(v, i)) * 10));
    }
    // Nobody wrote down what these do for a run: last of all, and out of the way of the road and the others
    if (v.rooms[k].biome)
        return out(Math.min(20, (0, board_ts_1.gap)(v, i)) * 0.1);
    if ((0, rooms_ts_1.isVault)(v.rooms[k])) {
        // Connected ones are gone after the run, the others stay when the temple closes
        const far = (0, board_ts_1.gap)(v, i);
        if (w.inside.has(i))
            costs.push({ t: 'used' });
        else
            gains.push({ t: 'stays' });
        return out((w.inside.has(i) ? 0 : 60 - Math.min(20, Math.abs(far - 2)) * 6) + (FIRST[k] ?? 0) + ((0, board_ts_1.colOf)(i) - (0, board_ts_1.rowOf)(i)) * 0.01);
    }
    if (goal === 'rush' || goal === 'vaults') {
        const list = aims(v, goal).map((a) => ({ ...a, was: (0, board_ts_1.gap)(v, a.cell), now: (0, board_ts_1.gap)(w, a.cell) })), next = list.find((a) => a.was > 0), step = next ? steps(next.was, next.now) : 0;
        const side = list.filter((a) => a !== next).reduce((s, a) => s + steps(a.was, a.now), 0), onWay = step > 0 || (side > 0 && k === 'path');
        if (next && step > 0)
            gains.push(next.now ? { t: 'closer', to: next, left: next.now } : { t: 'reached', to: next });
        for (const a of list)
            if (a !== next && a.now < a.was && (goal === 'rush' || !a.now))
                gains.push(a.now ? { t: 'closer', to: a, left: a.now } : { t: 'reached', to: a });
        for (const a of list)
            if (a.now > a.was && (goal === 'rush' || a === next))
                costs.push({ t: 'longer', to: a });
        if (step > 0 && k !== 'path')
            costs.push({ t: 'clear' });
        // The way goes on through the open sides
        const away = step > 0 && exits !== undefined && !!next && !board_ts_1.NEAR[i].some((j) => (0, board_ts_1.isOpen)(w.exits, i, j) && apart(j, next.cell) < apart(i, next.cell));
        if (away)
            costs.push({ t: 'away' });
        const off = Math.min(9, ...board_ts_1.ALL.filter((j) => v.board[j] === 'path' && v.inside.has(j)).map((j) => apart(i, j)));
        if (!onWay && k === 'path')
            costs.push({ t: 'waste' });
        if (!onWay && k !== 'path') {
            if (off > 1)
                gains.push({ t: 'bait' });
            if (off < 2)
                costs.push({ t: 'onroad' });
        }
        return out(step * 100 + side * (goal === 'rush' ? 30 : 8) - (away ? 45 : 0) - (step > 0 && k !== 'path' ? 25 : 0) + (onWay ? 0 : k === 'path' ? -30 : Math.min(off, 4) * 3) + Math.min(6, (total(w, 'money', price) - total(v, 'money', price)) * 0.2));
    }
    const needs = (r) => v.rooms[r].power > 0, spots = (x) => { let n = 0; for (const j of x.lit)
        if (!x.board[j])
            n++; return n; };
    const lost = [...new Set(rest)].filter((r) => r !== 'path' && board_ts_1.ALL.some((j) => (0, board_ts_1.fits)(v, j, r)) && !board_ts_1.ALL.some((j) => (0, board_ts_1.fits)(w, j, r))), took = v.lit.has(i) && !needs(k) && k !== 'path' && rest.some(needs);
    if (took)
        costs.push({ t: 'power', left: spots(w) });
    for (const r of lost)
        costs.push({ t: 'lost', k: r });
    const ends = k !== 'path' && w.adj[i].filter((j) => w.inside.has(j)).length < 2;
    if (ends)
        costs.push({ t: 'ends' });
    return out(total(w, goal, price) - total(v, goal, price) - (took ? 14 : 0) - (ends ? 0.5 : 0) - lost.length * 10 + (k === 'path' ? (spots(w) - spots(v)) * 2 : 0));
}
/** Every place for a card, the best first. */
function places(v, k, rest, goal, price, exits) {
    return board_ts_1.ALL.filter((i) => (0, board_ts_1.fits)(v, i, k, exits) && (!v.rooms[k].free || !v.open || v.open.includes(i))).map((i) => effect(v, i, k, rest, goal, price, exits)).sort((a, b) => b.score - a.score);
}
/** In which order and where the hand goes: after each card the best few boards are kept. */
function plan(v, hand, goal, price, wide = 40) {
    let beams = [{ v, left: [...hand], steps: [], s: 0 }], best = beams[0];
    while (beams.length) {
        const next = [];
        for (const b of beams) {
            // The console's rooms don't change each other: one fixed order for them is enough
            const free = b.left.filter((x) => v.rooms[x.k].free).sort((x, y) => turn(v, y.k, goal) - turn(v, x.k, goal))[0];
            for (const c of b.left.filter((x, n) => (v.rooms[x.k].free ? x === free : b.left.findIndex((y) => y.k === x.k && y.exits === x.exits) === n))) {
                const left = b.left.filter((x) => x !== c);
                for (const e of places(b.v, c.k, left.map((x) => x.k), goal, price, c.exits).slice(0, 5))
                    next.push({ v: e.after, left, steps: [...b.steps, { ...c, i: e.i }], s: b.s + e.score * (1 - b.steps.length * 0.002) });
            }
        }
        const seen = new Set();
        beams = next.sort((a, b) => b.s - a.s).filter((b) => { const id = `${b.v.board.join()} ${JSON.stringify(b.v.exits)}`; return seen.has(id) ? false : (seen.add(id), true); }).slice(0, wide);
        if (beams[0])
            best = beams[0];
    }
    return goal === 'rush' || goal === 'vaults' ? wayFirst(v, best.steps, goal) : best.steps;
}
/** The same places in another order: what brings the next aim closer is laid first, in case the player stops halfway. */
function wayFirst(v, steps, goal) {
    const left = [...steps], out = [];
    let w = v;
    while (left.length) {
        const can = left.filter((s) => (0, board_ts_1.fits)(w, s.i, s.k, s.exits)), next = aims(w, goal).find((a) => (0, board_ts_1.gap)(w, a.cell) > 0);
        if (!can.length)
            return [...steps];
        const after = (s) => effect(w, s.i, s.k, [], goal, () => null, s.exits).after, s = can.find((c) => c.k === 'key') ?? (next && can.map((c) => ({ c, d: (0, board_ts_1.gap)(after(c), next.cell) })).filter((x) => x.d < (0, board_ts_1.gap)(w, next.cell)).sort((a, b) => a.d - b.d)[0]?.c) ?? can[0];
        w = after(s);
        out.push(s);
        left.splice(left.indexOf(s), 1);
    }
    return out;
}

})(modules['./plan.ts'],k=>modules[k]);
// temple/look
modules['./look.ts']={};
((exports,require)=>{
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.refsOf = void 0;
exports.readConsole = readConsole;
const board_ts_1 = require("./board.ts");
/** Distances in game heights: from one place to the next, the first place behind the way in, the column of the cards. Measured on the game at 16:9. */
const STEP = { x: 0.04836, y: 0.04142 }, ENTRY_Y = 0.6484, SIZE = 0.0382, CARDS = { x: 0.2624, y: 0.4862, step: 0.1003 }, HAND = 6;
const G = 20;
/** The icon on a small grid. gray: how the game draws what isn't open yet. */
function refOf(m, gray) {
    const n = m.size, v = new Float32Array(G * G * 3), w = new Float32Array(G * G);
    for (let y = 0; y < G; y++)
        for (let x = 0; x < G; x++) {
            let s = 0, c = 0;
            const t = [0, 0, 0], k = y * G + x;
            for (let j = Math.floor(y * n / G); j < (y + 1) * n / G && j < n; j++)
                for (let i = Math.floor(x * n / G); i < (x + 1) * n / G && i < n; i++) {
                    const o = (j * n + i) * 4, a = m.px[o + 3] / 255, l = 0.3 * m.px[o] + 0.59 * m.px[o + 1] + 0.11 * m.px[o + 2];
                    c++;
                    s += a;
                    for (let q = 0; q < 3; q++)
                        t[q] += (gray ? l : m.px[o + q]) * a + 18 * (1 - a); // on the dark ground of a room
                }
            // What is see-through shows the room behind it, which looks different every time
            w[k] = s / c < 0.25 ? 0 : s / c;
            for (let q = 0; q < 3; q++)
                v[k * 3 + q] = t[q] / c;
        }
    let s = 0, a = 0, len = 0;
    for (let k = 0; k < G * G; k++)
        for (let q = 0; q < 3; q++) {
            s += w[k];
            a += w[k] * v[k * 3 + q];
        }
    const mean = a / s;
    for (let k = 0; k < G * G; k++)
        for (let q = 0; q < 3; q++)
            len += w[k] * (v[k * 3 + q] - mean) ** 2;
    return { id: m.id, v, w, mean, len };
}
/** Only what hangs on nothing yet is drawn gray. None of these has tiers. */
const GRAY = ['atziri', 'architect', 'key', 'currency', 'gem', 'augment', 'tablet', 'unique', 'extract', 'water', 'mountain', 'grass', 'forest', 'swamp', 'desert'];
const refsOf = (marks) => marks.flatMap((m) => [refOf(m, false), ...(GRAY.includes(m.id) ? [refOf(m, true)] : [])]);
exports.refsOf = refsOf;
/** A square of the picture on the small grid; null if it lies outside. */
function cut(img, cx, cy, z) {
    const x0 = cx - z / 2, y0 = cy - z / 2, k = z / G, out = new Float32Array(G * G * 3);
    if (x0 < 0 || y0 < 0 || x0 + z > img.width || y0 + z > img.height)
        return null;
    for (let y = 0; y < G; y++)
        for (let x = 0; x < G; x++) {
            const xa = Math.round(x0 + x * k), xb = Math.min(img.width, Math.max(xa + 1, Math.round(x0 + (x + 1) * k))), ya = Math.round(y0 + y * k), yb = Math.min(img.height, Math.max(ya + 1, Math.round(y0 + (y + 1) * k))), o = (y * G + x) * 3;
            let r = 0, g = 0, b = 0, n = 0;
            for (let j = ya; j < yb; j++)
                for (let i = xa, p = (j * img.width + xa) * 4; i < xb; i++, p += 4) {
                    r += img.data[p];
                    g += img.data[p + 1];
                    b += img.data[p + 2];
                    n++;
                }
            if (n) {
                out[o] = r / n;
                out[o + 1] = g / n;
                out[o + 2] = b / n;
            }
        }
    return out;
}
/** How alike, at most 1. A flat place is like nothing. */
function alike(v, r) {
    let s = 0, a = 0;
    for (let k = 0; k < G * G; k++) {
        const w = r.w[k];
        if (w) {
            s += 3 * w;
            a += w * (v[k * 3] + v[k * 3 + 1] + v[k * 3 + 2]);
        }
    }
    a /= s;
    let ab = 0, aa = 0;
    for (let k = 0; k < G * G; k++) {
        const w = r.w[k];
        if (w)
            for (let q = 0; q < 3; q++) {
                const x = v[k * 3 + q] - a;
                ab += w * x * (r.v[k * 3 + q] - r.mean);
                aa += w * x * x;
            }
    }
    return aa < s * 40 ? 0 : ab / Math.sqrt(aa * r.len);
}
/** The most alike icon around a place. */
function bestFor(img, refs, x, y, z, reach, step) {
    const top = new Map();
    let hit = null;
    for (let j = -reach; j <= reach + 1e-6; j += step)
        for (let i = -reach; i <= reach + 1e-6; i += step) {
            const v = cut(img, x + i, y + j, z);
            if (v)
                for (const r of refs) {
                    const s = alike(v, r);
                    if (s > (top.get(r.id) ?? 0)) {
                        top.set(r.id, s);
                        if (!hit || s > hit.score)
                            hit = { id: r.id, score: s, gap: 0, x: x + i, y: y + j };
                    }
                }
        }
    if (hit)
        hit.gap = hit.score - Math.max(0, ...[...top].filter(([id]) => id !== hit.id).map(([, s]) => s));
    return hit;
}
const isSure = (h) => !!h && ((h.score >= 0.8 && h.gap >= 0.08) || (h.score >= 0.7 && h.gap >= 0.18));
/** Up right, down right, down left, up left, as steps along a column of letters (a) and against the numbers (b). The order is that of SIDES in board.ts. */
const WAYS = [[0, 1], [1, 0], [0, -1], [-1, 0]];
const reader = (img) => (x, y) => {
    const X = Math.floor(x), Y = Math.floor(y);
    if (X < 0 || Y < 0 || X + 1 >= img.width || Y + 1 >= img.height)
        return [0, 0, 0];
    const fx = x - X, fy = y - Y, o = (Y * img.width + X) * 4, down = img.width * 4, d = img.data, g = (q) => (d[o + q] * (1 - fx) + d[o + 4 + q] * fx) * (1 - fy) + (d[o + down + q] * (1 - fx) + d[o + down + 4 + q] * fx) * fy;
    return [g(0), g(1), g(2)];
};
/** The gold lines around a road, at each of its four sides: across it (closed), or along it to the next place (open). Red lines of power don't count: they have as much blue as green. */
function linesAt(at, X, Y, w) {
    const gold = (a, b) => { const p = at(X + (a + b) * w.sx, Y + (a - b) * w.sy); return p[1] - p[2]; };
    const most = (k, from, far, along) => { const [a, b] = WAYS[k]; let s = 0; for (const t of far) {
        let m = -99;
        for (let q = from; q <= from + 0.121; q += 0.02)
            m = Math.max(m, along ? gold(a * t + b * q, b * t + a * q) : gold(a * q + b * t, b * q + a * t));
        s += m;
    } return s / far.length; };
    const wall = [0, 1, 2, 3].map((k) => most(k, 0.14, [-0.13, -0.09, -0.05, 0.05, 0.09, 0.13], false)), arm = [0, 1, 2, 3].map((k) => Math.min(most(k, 0.14, [0.26, 0.3, 0.34], true), most(k, -0.26, [0.26, 0.3, 0.34], true)));
    return { wall, arm, sum: wall.reduce((s, x, k) => s + Math.max(x, arm[k]), 0) };
}
function floorAt(at, X, Y, w) {
    let r = 0, g = 0, b = 0, low = 255, high = 0;
    // Beside the middle of the road, where a red line of power can run
    for (const [m, n] of [[0.12, 0.12], [0.12, 0.08], [0.08, 0.12]])
        for (const s of [-1, 1])
            for (const t of [-1, 1]) {
                const p = at(X + (m * s + n * t) * w.sx, Y + (m * s - n * t) * w.sy);
                r += p[0] / 12;
                g += p[1] / 12;
                b += p[2] / 12;
                low = Math.min(low, p[1]);
                high = Math.max(high, p[1]);
            }
    return { floor: g, brown: r - b, spread: high - low };
}
/** The open sides of a Path, or null if there is no road here: its floor is brown, an empty place nearly black. */
function roadAt(at, X, Y, w, light) {
    const f = floorAt(at, X, Y, w);
    if (f.floor < light.floor * 0.5 || f.brown < light.brown * 0.4 || f.spread > light.floor * 1.1)
        return null;
    const l = linesAt(at, X, Y, w);
    return l.sum < light.lines * 0.42 ? null : l.arm.reduce((s, a, k) => s + (a > l.wall[k] ? 1 << k : 0), 0);
}
/** The frame of a room is gold. A green one is only the shadow of the card under the mouse, or a place it may go to. */
function frameAt(at, X, Y, w, light) {
    let red = 0, gold = 0;
    for (const [a, b] of WAYS)
        for (const t of [-0.24, 0.24]) {
            let m = [0, 0, 0];
            for (let q = 0.28; q <= 0.5; q += 0.01) {
                const A = a * q + b * t, B = b * q + a * t, p = at(X + (A + B) * w.sx, Y + (A - B) * w.sy);
                if (p[1] - p[2] > m[1] - m[2])
                    m = p;
            }
            red += (m[0] - m[1]) / 8;
            gold += (m[1] - m[2]) / 8;
        }
    return gold < light.lines * 0.1 ? null : red > 1 ? 'gold' : red < 0 || gold < light.lines * 0.18 ? 'green' : 'gold';
}
/** How much greener than anything else the frame of an empty place is, at the side where it is least: a card may cover a part of it. */
function greenAt(at, X, Y, w) {
    return WAYS.map(([a, b]) => {
        let s = 0;
        for (const t of [-0.3, -0.2, -0.1, 0.1, 0.2, 0.3]) {
            let m = -99;
            for (let q = 0.34; q <= 0.5; q += 0.01) {
                const A = a * q + b * t, B = b * q + a * t, p = at(X + (A + B) * w.sx, Y + (A - B) * w.sy);
                m = Math.max(m, p[1] - Math.max(p[0], p[2]));
            }
            s += m / 6;
        }
        return s;
    }).sort((p, q) => p - q)[1];
}
/** The places that are lit up. Most empty ones never are, so they show how green the picture is by itself; and the last lit one has to be twice as green as the next, or none counts. */
function litAt(at, w, empty, light) {
    const all = empty.map((i) => { const [x, y] = spot(w, i); return [i, greenAt(at, x, y, w)]; }), usual = Math.max(0, all.map(([, g]) => g).sort((p, q) => p - q)[all.length >> 1] ?? 0);
    const up = all.map(([i, g]) => [i, g - usual]).sort((p, q) => q[1] - p[1]), n = up.findLastIndex(([, g], j) => g >= 1.2 && g >= 2 * (up[j + 1]?.[1] ?? 0)) + 1, lit = up.slice(0, n).map(([i]) => i).sort((p, q) => p - q);
    // The place under the mouse is green because of the card held over it, and tells nothing about the others
    return lit.every((i) => { const [x, y] = spot(w, i); return floorAt(at, x, y, w).spread > light.floor * 0.7; }) ? [] : lit;
}
/** The Roman number at the lower right of an icon; none is tier I. */
function tierAt(at, X, Y, w, light) {
    const k = w.sx / 54.4, bright = Math.min(1.2, light.lines / 90), ink = (from, to) => Array.from({ length: 24 }, (_, i) => { let s = 0, n = 0; for (let y = from; y <= to; y++, n++) {
        const p = at(X + (8 + i) * k, Y + y * k);
        s += Math.max(p[0], p[1]);
    } return s / n; });
    // Counted by its strokes: they stand five to six pixels apart on a screen 1125 pixels high, with a dark gap after each
    const p = ink(13, 18), peak = (from, to) => { let m = from; for (let i = from; i <= to; i++)
        if ((p[i] ?? 0) > (p[m] ?? 0))
            m = i; return m; }, low = (from, to) => Math.min(...p.slice(from, to + 1)), deep = 23 * bright;
    const one = peak(0, 6), two = peak(one + 4, one + 7), v1 = low(one + 1, two - 1);
    if (p[one] < 55 * bright || p[one] - v1 < deep || p[two] - v1 < deep)
        return 1;
    // IV ends in one point where III has two feet
    const foot = ink(18, 20), mid = Math.max(...foot.slice(two + 2, two + 5)), sides = Math.max(foot[two], foot[two + 6] ?? 0);
    if (mid - sides > deep)
        return 4;
    const three = peak(two + 4, two + 7), v2 = low(two + 1, three - 1), v3 = low(three + 1, three + 4);
    // The third stroke is as bright as the others; what is only the wall behind them is not
    const like = Math.max(deep, 0.6 * (Math.min(p[one], p[two]) - v1));
    return p[three] - v2 >= like && p[three] - v3 >= deep ? 3 : 2;
}
/** How high the title bar is when the game runs in a window: rows of one colour at the top. 0: there is none. */
function titleBar({ width, height, data }) {
    const px = (x, y, c) => data[(y * width + x) * 4 + c], xs = Array.from({ length: 40 }, (_, i) => Math.round(width * (0.3 + 0.012 * i))), same = (y) => xs.every((x) => [0, 1, 2].every((c) => Math.abs(px(x, y, c) - px(xs[0], 4, c)) < 7));
    let y = 4;
    while (y < height * 0.1 && same(y))
        y++;
    return y >= 20 && y < height * 0.1 ? y : 0;
}
/** Where the board can be, by Atziri's head: one place for each size the game can have in this picture. */
function find(img, refs) {
    const queen = refs.filter((r) => r.id === 'atziri'), bar = titleBar(img), wide = Math.min(img.height, img.width * 9 / 16), sizes = [[0, img.height], ...(wide < img.height ? [[(img.height - wide) / 2, wide]] : []), ...(bar ? [[bar, img.height - bar - 1]] : [])];
    return sizes.flatMap(([top, h]) => {
        const sx = STEP.x * h, sy = STEP.y * h, x = img.width / 2 + 5 * sx, y = top + ENTRY_Y * h - 9 * sy, z = SIZE * h, a = bestFor(img, queen, x, y, z, h * 0.036, h * 0.004);
        if (!a || a.score < 0.55)
            return [];
        const b = bestFor(img, queen, a.x, a.y, z, h * 0.004, h * 0.001);
        return b.score >= 0.75 ? [{ w: { x: b.x - 9 * sx, y: b.y + 9 * sy, sx, sy }, z }] : [];
    });
}
const spot = (w, i) => { const c = (0, board_ts_1.colOf)(i) - (0, board_ts_1.colOf)(board_ts_1.IN), r = (0, board_ts_1.rowOf)(board_ts_1.IN) - (0, board_ts_1.rowOf)(i); return [w.x + (c + r) * w.sx, w.y + (c - r) * w.sy, c + r, c - r]; };
/** Offset and step of a line through these points. */
function line(p, step) {
    const n = p.length, mx = p.reduce((s, [x]) => s + x, 0) / n, my = p.reduce((s, [, y]) => s + y, 0) / n, xx = p.reduce((s, [x]) => s + (x - mx) ** 2, 0), k = n >= 4 && xx > 60 ? p.reduce((s, [x, y]) => s + (x - mx) * (y - my), 0) / xx : step;
    return Math.abs(k / step - 1) > 0.03 ? [my - step * mx, step] : [my - k * mx, k];
}
/** What the picture shows, or null if it isn't the Temple Console; tell: why, for the page. */
function readConsole(img, refs, tell = () => { }) {
    const found = find(img, refs), at = reader(img), why = [];
    // With the wrong size hardly any icon fits, so the one with the most rooms is right
    const best = found.map((f) => readAt(img, refs, at, f, (w) => why.push(w))).reduce((a, b) => (b && (!a || b.sure > a.sure) ? b : a), null);
    if (!best)
        tell(why[0] ?? 'no console');
    return best && best.seen;
}
function readAt(img, refs, at, f, tell) {
    const { z } = f, rooms = refs.filter((r) => r.id !== 'atziri'), few = z * 0.09, board = board_ts_1.ALL.map(() => null), tier = board_ts_1.ALL.map(() => 0), exits = {}, hits = [];
    const shadows = new Set(), [dx, dy] = spot(f.w, board_ts_1.IN), light = { ...floorAt(at, dx, dy, f.w), lines: linesAt(at, dx, dy, f.w).sum };
    if (light.floor < 7 || light.brown < 3 || light.lines < 18) {
        tell('no way in');
        return null;
    }
    const unclear = [];
    let w = f.w;
    for (const i of board_ts_1.ALL) {
        const [x, y] = spot(w, i), h = bestFor(img, rooms, x, y, z, few, few / 2);
        if (!isSure(h))
            continue;
        if (frameAt(at, h.x, h.y, w, light) === 'green')
            shadows.add(i);
        else {
            board[i] = h.id;
            hits.push({ i, x: h.x, y: h.y });
        }
    }
    if (hits.length) {
        const [x, sx] = line([[9, f.w.x + 9 * f.w.sx], ...hits.map((p) => [spot(w, p.i)[2], p.x])], w.sx), [y, sy] = line([[-9, f.w.y - 9 * f.w.sy], ...hits.map((p) => [spot(w, p.i)[3], p.y])], w.sy);
        w = { x, y, sx, sy };
    }
    for (const i of board_ts_1.ALL) {
        const [x, y] = spot(w, i);
        if (shadows.has(i))
            continue;
        if (board[i]) {
            tier[i] = GRAY.includes(board[i]) || board[i] === 'vault' ? 1 : tierAt(at, x, y, w, light);
            continue;
        }
        const e = roadAt(at, x, y, w, light);
        if (e !== null) {
            board[i] = 'path';
            tier[i] = 1;
            exits[i] = e;
            continue;
        }
        const g = floorAt(at, x, y, w);
        if (g.floor > light.floor * 1.3 && g.spread > light.floor && frameAt(at, x, y, w, light) === 'gold')
            unclear.push(i);
    }
    if (!board[board_ts_1.IN]) {
        tell('no way in');
        return null;
    }
    return { sure: hits.length, seen: { spots: board_ts_1.ALL.map(i => spot(w, i).slice(0, 2)), board, tier, exits, unclear, lit: litAt(at, w, board_ts_1.ALL.filter((i) => !board[i] && !unclear.includes(i)), light), ...handOf(img, at, rooms, w, z, light) } };
}
/** The cards stand under each other on the left, the middle of them always at the same height. On a wide screen they stand at its edge or keep their distance to the board: where more of them are found. */
function handOf(img, at, refs, w, z, light) {
    const h = w.sx / STEP.x, edge = CARDS.x * h, beside = w.x + (CARDS.x - 16 / 18 + 0.1929) * h, a = columnAt(edge, img, at, refs, w, z, light);
    return Math.abs(edge - beside) < h * 0.03 ? a : [a, columnAt(beside, img, at, refs, w, z, light)].sort((p, q) => q.hand.length - p.hand.length)[0];
}
function columnAt(X, img, at, refs, w, z, light) {
    const h = w.sx / STEP.x, Y = w.y + (CARDS.y - ENTRY_Y) * h, known = new Map(), cards = refs.filter((r) => r.id !== 'architect');
    /** m: half steps from the middle. */
    const card = (m) => {
        if (known.has(m))
            return known.get(m);
        // The column stands a few pixels higher or lower, depending on how many cards there are
        const y = Y + m * CARDS.step * h / 2, near = bestFor(img, cards, X, y, z, h * 0.012, h * 0.003), hit = near && near.score > 0.5 ? bestFor(img, cards, near.x, near.y, z, h * 0.002, h * 0.001) : null;
        let c = isSure(hit) ? { k: hit.id } : null;
        if (!c) {
            // A Path has no icon, only its road: it is where the lines are strongest
            let most = 0, top = -99, x0 = X, y0 = y;
            for (let j = -6; j <= 6; j++)
                for (let i = -3; i <= 3; i++) {
                    const a = X + i * h * 0.0018, b = y + j * h * 0.0018, { sum } = linesAt(at, a, b, w), s = sum / light.lines - 0.3 * floorAt(at, a, b, w).spread / light.floor;
                    most = Math.max(most, sum);
                    if (s > top) {
                        top = s;
                        x0 = a;
                        y0 = b;
                    }
                }
            const e = roadAt(at, x0, y0, w, light);
            // A road goes in and out again; what has a single open side is an icon that isn't known here
            c = e && e & (e - 1) ? { k: 'path', exits: e } : e || most > light.lines * 0.42 ? 'odd' : null;
        }
        known.set(m, c);
        return c;
    };
    let hand = [], score = 0;
    for (let n = 1; n <= HAND; n++) {
        // Between two cards there are lines too, but no icon
        const all = Array.from({ length: n }, (_, j) => card(2 * j - (n - 1))), there = all.filter((c) => c !== null), s = there.reduce((q, c) => q + (c === 'odd' ? 0.4 : c.k === 'path' ? 0.9 : 1), 0) - 2 * (n - there.length);
        if (s > 0 && s >= score) {
            score = s;
            hand = there;
        }
    }
    return { hand: hand.filter((c) => c !== 'odd'), unsure: hand.filter((c) => c === 'odd').length };
}

})(modules['./look.ts'],k=>modules[k]);
