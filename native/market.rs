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
