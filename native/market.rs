use super::*;
// Inclusive quartiles of the lowest comparable offer from each seller.
pub fn range(data: &Value) -> Value {
    let mut values: Vec<_> = data["values"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(Value::as_f64)
        .collect();
    values.sort_by(f64::total_cmp);
    let mut v = values.as_slice();
    if v.is_empty() {
        return Value::Null;
    }
    let q = |a: &[f64], n: usize| {
        let pos = (a.len() - 1) * n;
        let i = pos / 4;
        let r = pos % 4;
        (a[i] * (4 - r) as f64 + a[(i + 1).min(a.len() - 1)] * r as f64) / 4.
    };
    // Trim isolated tails only. Keep at least three offers and never
    // manufacture a central cluster from two equally populated price levels.
    while v.len() >= 4 {
        let median = q(v, 2);
        let start = v.partition_point(|x| *x < median * 0.3);
        let end = v.partition_point(|x| *x <= median / 0.3);
        let next = &v[start..end];
        if next.len() < 3 || next.len() == v.len() || next.len() * 2 <= values.len() {
            break;
        }
        v = next;
    }
    let mut confidence = 0;
    if v.len() >= 4 && q(v, 3) <= 3. * q(v, 1) {
        confidence = if v.len() >= 8 && q(v, 3) <= 1.6 * q(v, 1) && data["anonymous"] != true {
            2
        } else {
            1
        }
    }
    json!([v[0], q(v, 2), v.last(), v.len(), confidence, q(v, 1), q(v, 3), values.len()-v.len()])
}
pub fn floor(data: &Value) -> Value {
    let min = data["min"].as_f64().unwrap();
    let indexes: Vec<_> = data["values"]
        .as_array()
        .unwrap()
        .iter()
        .enumerate()
        .filter_map(|(i, x)| {
            x.as_f64()
                .filter(|v| format!("{v:.2}").parse::<f64>().unwrap_or(0.) >= min)
                .map(|_| i)
        })
        .collect();
    json!(indexes)
}

// Each row contains an offer index, a group-local seller number and its price.
// Sort seller minima once and skip the current seller by rank for each comparison.
pub fn review(data: &Value) -> Value {
    use std::collections::HashMap;
    let mut output = Vec::new();
    for (group_id, group) in data["groups"].as_array().unwrap().iter().enumerate() {
        let mut minima = HashMap::<u64, f64>::new();
        let mut offers = Vec::new();
        for row in group.as_array().unwrap() {
            let seller = row[1].as_u64().unwrap();
            let price = row[2].as_f64().unwrap();
            if price <= 0.0 || !price.is_finite() { continue; }
            minima.entry(seller).and_modify(|p| *p = p.min(price)).or_insert(price);
            offers.push((row[0].as_u64().unwrap(), seller, price));
        }
        let mut sorted: Vec<_> = minima.into_iter().collect();
        sorted.sort_unstable_by(|a,b| a.1.total_cmp(&b.1));
        let ranks: HashMap<_,_> = sorted.iter().enumerate().map(|(i,x)| (x.0,i)).collect();
        let mut clean = HashMap::<u64, f64>::new();
        let mut warnings = Vec::new();
        // A low cluster can hide itself from leave-one-out quartiles.
        // Require a known base, a large break and a tight independent majority.
        let mut cluster = None;
        if data["known_base"][group_id] == true && sorted.len() >= 8 {
            for cut in (3..=sorted.len()*2/5).rev() {
                let peers = &sorted[cut..];
                let count = peers.len();
                let mid = (peers[(count-1)/2].1 + peers[count/2].1) / 2.0;
                let ceiling = sorted[cut-1].1;
                if ceiling <= peers[0].1 * 0.4 && peers[0].1 >= mid * 0.75
                    && peers[(count-1)*3/4].1 <= mid * 1.3 {
                    cluster = Some((ceiling, mid, count));
                    break;
                }
            }
        }
        let n = sorted.len().saturating_sub(1);
        for (index,seller,price) in offers {
            if let Some((ceiling, mid, count)) = cluster {
                if price <= ceiling {
                    warnings.push(json!([index,mid,count]));
                    continue;
                }
            }
            if n >= 4 {
                let rank = ranks[&seller];
                let peer = |i: usize| sorted[i + usize::from(i >= rank)].1;
                let mid = (peer((n-1)/2) + peer(n/2)) / 2.0;
                if peer(n/4) >= 0.7*mid && peer((n-1)*3/4) <= 1.6*mid && price < 0.7*mid {
                    warnings.push(json!([index,mid,n]));
                    continue;
                }
            }
            clean.entry(seller).and_modify(|p| *p = p.min(price)).or_insert(price);
        }
        let band = if clean.len() >= 4 {
            range(&json!({"values":clean.into_values().collect::<Vec<_>>(),"anonymous":false}))
        } else {Value::Null};
        output.push(json!([warnings,band]));
    }
    Value::Array(output)
}
