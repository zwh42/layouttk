//! Small, fully consumed request grammar. General language interpretation
//! belongs to the host agent. Never discard trailing constraints or run text.
use crate::{Error, Result};
use regex_lite::{Captures, Regex};
use serde_json::{Value, json};
use std::collections::BTreeMap;
use std::sync::LazyLock;

// Expressions are anchored at the unconsumed input. A length has two
// captures (number, unit). A pair has four, and may share its last unit.
// A trailing pitch label must end a clause to distinguish "80x40 nm pitch
// 200 nm" from "80x40 nm, 200 nm pitch".
static RULES: LazyLock<Vec<(&str, Regex)>> = LazyLock::new(|| {
    [
        ("layer", r"(?:(?:layer|图?层|第){is})?([0-9]+) */ *([0-9]+) *(?:图?层)?上?"),
        ("grid", r"(?:dbu|grid|网格){is}{length}"),
        ("origin", r"(?:origin|原点|起点){is}\( *(-?{number}) *, *(-?{number}) *\) *{unit}"),
        ("pitch_x", r"(?:x[ -]?pitch|x *(?:方向)?周期|横向周期|水平周期){is}{length}"),
        ("pitch_y", r"(?:y[ -]?pitch|y *(?:方向)?周期|纵向周期|垂直周期){is}{length}"),
        ("pitch", r"(?:pitch|周期|中心距|中心间距|步距){is}{one_or_pair}"),
        ("gap", r"(?:(?:edge )?gap|边到边间距|边间距|间隙){is}{one_or_pair}"),
        ("pitch", r"{one_or_pair} *pitch *(?:[,;。]|$)"),
        ("gap", r"{one_or_pair} *(?:edge )?gap *(?:[,;。]|$)"),
        ("size", r"(?:(?:size|尺寸|大小|长宽){is})?{pair}"),
        ("width", r"(?:width|宽度?){is}{length}"),
        ("height", r"(?:height|高度?){is}{length}"),
        ("side", r"(?:side(?: length)?|边长){is}{length}"),
        ("radius", r"(?:radius|半径){is}{length}"),
        ("diameter", r"(?:diameter|直径){is}{length}"),
        ("radius", r"{length} *radius"),
        ("diameter", r"{length} *diameter"),
        ("pixel", r"(?:pixel(?: size)?|像素(?:尺寸|大小)?|每像素){is}{length}"),
        ("pixel", r"{length} *(?:/ *px|/ *pixel|/ *像素|per pixel)"),
        ("channel", r"(?:(?:keep|只?保留) *)?(luma|gr[ae]y(?:scale)?|red|green|blue|alpha|灰度|透明度|红色|绿色|蓝色)(?:通道|值)?"),
        ("comparison", r"(>=|≥|大于等于|不低于|>|大于|高于|<=|≤|小于等于|不高于|<|低于|小于) *([0-9]+)"),
        ("threshold", r"(?:threshold|阈值){is}([0-9]+)"),
        ("foreground", r"(?:(?:keep|保留|填充) *)?(light|dark|亮部|暗部)"),
        ("count", r"([0-9]+) *(?:x|by) *([0-9]+)"),
        ("named_count", r"([0-9]+) *(?:列|columns?) *(?:x|by|,|and)? *([0-9]+) *(?:行|rows?)"),
        ("rows_first", r"([0-9]+) *(?:行|rows?) *(?:x|by|,|and)? *([0-9]+) *(?:列|columns?)"),
        ("shape", r"(rectangles?|矩形|长方形|squares?|正方形|方块|circles?|disks?|圆盘|圆形?|images?|图像|图片)"),
        ("array", r"(?:pattern )?array|(?:图案)?阵列"),
        ("side", r"{length}"),
        ("", r"(?:please|create|draw|generate|make|convert|from|to|of|an?|the|with|and|on|file)(?: |$)|oas(?:is)?|请|帮我|生成|创建|绘制|画|一个|个|的|在|根据|从|把|将|转换?为|文件|[,;。]+"),
    ].into_iter().map(|(field, re)| {
        let pattern = format!("^(?:{re})")
            .replace("{is}", " *(?:为|=|:|of |is )? *")
            .replace("{one_or_pair}", "({number}) *(?:{unit}? *(?:x|by) *({number}) *)?{unit}")
            .replace("{pair}", "({number}) *{unit}? *(?:x|by) *({number}) *{unit}")
            .replace("{length}", "({number}) *{unit}")
            .replace("{number}", "(?:[0-9]+(?:[.][0-9]+)?|[.][0-9]+)")
            .replace("{unit}", "(nm|um|纳米|微米)");
        (field, Regex::new(&pattern).expect("constant request grammar"))
    }).collect()
});

fn pm(value: &str, unit: &str) -> Result<i128> {
    let scale = if matches!(unit, "nm" | "纳米") {
        3
    } else {
        6
    };
    let (whole, frac) = value.split_once('.').unwrap_or((value, ""));
    let frac = frac.trim_end_matches('0');
    if frac.len() > scale {
        return Err(Error::invalid(
            "use whole picometres or supply an integer DBU specification",
        ));
    }
    let digits = format!("{whole}{frac}{}", "0".repeat(scale - frac.len()));
    digits
        .parse()
        .map_err(|_| Error::invalid("physical dimension out of range"))
}

fn integer(value: &str) -> Result<u32> {
    value
        .parse()
        .map_err(|_| Error::invalid("expected an unsigned 32-bit integer"))
}

fn take<'a>(fields: &mut BTreeMap<&str, Captures<'a>>, key: &str) -> Result<Captures<'a>> {
    fields
        .remove(key)
        .ok_or_else(|| Error::invalid(format!("missing {key} in generation prompt")))
}

// Normalize comparisons on integer channels to the same two half-open ranges
// as the JSON format. This keeps the cutoff pixel on the requested side.
fn selection(fields: &mut BTreeMap<&str, Captures<'_>>) -> Result<(u8, &'static str)> {
    let threshold = |s: &str| {
        s.parse::<u8>()
            .map_err(|_| Error::invalid("threshold must be 0..255"))
    };
    if let Some(c) = fields.remove("comparison") {
        let t = threshold(&c[2])?;
        return Ok(match &c[1] {
            ">=" | "≥" | "大于等于" | "不低于" => (t, "light"),
            "<" | "低于" | "小于" => (t, "dark"),
            ">" | "大于" | "高于" => match t.checked_add(1) {
                Some(n) => (n, "light"),
                None => (0, "dark"),
            },
            _ => match t.checked_add(1) {
                Some(n) => (n, "dark"),
                None => (0, "light"),
            },
        });
    }
    let value = threshold(&take(fields, "threshold")?[1])?;
    let foreground = match &take(fields, "foreground")?[1] {
        "light" | "亮部" => "light",
        _ => "dark",
    };
    Ok((value, foreground))
}

pub(super) fn parse(text: &str) -> Result<Value> {
    let normalized = text
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_ascii_lowercase()
        .replace(['×', '*'], "x")
        .replace(['µ', 'μ'], "u")
        .replace(['，', '、'], ",")
        .replace('：', ":")
        .replace('；', ";")
        .replace('（', "(")
        .replace('）', ")");
    let mut rest = normalized.trim_end_matches('.');
    let mut fields = BTreeMap::new();
    while !rest.is_empty() {
        let Some((name, tokens)) = RULES
            .iter()
            .find_map(|(name, re)| re.captures(rest).map(|c| (*name, c)))
        else {
            return Err(Error::invalid(format!(
                "unrecognized prompt near {:?}; use explicit pitch or edge gap and nm/um, or a v1 JSON specification",
                rest.chars().take(32).collect::<String>()
            )));
        };
        rest = rest[tokens[0].len()..].trim_start();
        if !name.is_empty() && fields.insert(name, tokens).is_some() {
            return Err(Error::invalid(format!(
                "duplicate {name} in generation prompt"
            )));
        }
    }

    let grid = fields
        .remove("grid")
        .map(|c| pm(&c[1], &c[2]))
        .transpose()?
        .unwrap_or(1000);
    if grid <= 0 || grid > i128::from(u32::MAX) {
        return Err(Error::invalid(
            "use a positive grid of at most 4294967295 pm",
        ));
    }
    let dbu = |value: &str, unit: &str| -> Result<i64> {
        let length = pm(value, unit)?;
        if length % grid != 0 {
            return Err(Error::invalid("dimension is off the requested DBU grid"));
        }
        i64::try_from(length / grid)
            .map_err(|_| Error::invalid("coordinate exceeds signed 64-bit DBU"))
    };
    let positive = |value: &str, unit: &str| -> Result<i64> {
        let length = dbu(value, unit)?;
        if length <= 0 {
            return Err(Error::invalid("dimensions and pitch must be positive"));
        }
        Ok(length)
    };
    let length = |c: Captures| positive(&c[1], &c[2]);
    let pair = |c: Captures, allow_zero: bool| -> Result<[i64; 2]> {
        let x = dbu(&c[1], c.get(2).map_or(&c[4], |m| m.as_str()))?;
        let y = if let Some(n) = c.get(3) {
            dbu(n.as_str(), &c[4])?
        } else {
            x
        };
        if !allow_zero && (x == 0 || y == 0) {
            return Err(Error::invalid("dimensions and pitch must be positive"));
        }
        Ok([x, y])
    };
    let c = take(&mut fields, "layer")?;
    let layer = [integer(&c[1])?, integer(&c[2])?];
    let origin = if let Some(c) = fields.remove("origin") {
        [dbu(&c[1], &c[3])?, dbu(&c[2], &c[3])?]
    } else {
        [0, 0]
    };

    let shape = take(&mut fields, "shape")?;
    let (element, span) = match &shape[1] {
        "rectangle" | "rectangles" | "矩形" | "长方形" | "square" | "squares" | "正方形"
        | "方块" => {
            let size = if matches!(&shape[1], "square" | "squares" | "正方形" | "方块") {
                [length(take(&mut fields, "side")?)?; 2]
            } else if let Some(c) = fields.remove("size") {
                pair(c, false)?
            } else {
                [
                    length(take(&mut fields, "width")?)?,
                    length(take(&mut fields, "height")?)?,
                ]
            };
            (
                json!({"kind":"rectangle","layer":layer,"corner1":[0,0],"corner2":size}),
                Some(size),
            )
        }
        "image" | "images" | "图片" | "图像" => {
            let pixel = length(take(&mut fields, "pixel")?)?;
            let (threshold, foreground) = selection(&mut fields)?;
            let channel = take(&mut fields, "channel")?;
            let channel = match &channel[1] {
                "灰度" | "gray" | "grey" | "grayscale" | "greyscale" => "luma",
                "透明度" => "alpha",
                "红色" => "red",
                "绿色" => "green",
                "蓝色" => "blue",
                s => s,
            };
            (
                json!({"kind":"image","layer":layer,"origin":[0,0],"pixel_size":pixel,
                    "channel":channel,"threshold":threshold,"foreground":foreground}),
                None,
            )
        }
        _ => {
            let radius = if let Some(c) = fields.remove("diameter") {
                let d = length(c)?;
                if d % 2 != 0 {
                    return Err(Error::invalid(
                        "diameter requires a finer grid for the radius",
                    ));
                }
                d / 2
            } else {
                length(take(&mut fields, "radius")?)?
            };
            let d = radius
                .checked_mul(2)
                .ok_or_else(|| Error::invalid("diameter overflow"))?;
            (
                json!({"kind":"circle","layer":layer,"center":[0,0],"radius":radius}),
                Some([d, d]),
            )
        }
    };
    let mut reference = json!({"kind":"reference","target":"PATTERN","origin":origin});
    let count = if let Some(c) = fields.remove("rows_first") {
        Some((integer(&c[2])?, integer(&c[1])?))
    } else if let Some(c) = fields
        .remove("count")
        .or_else(|| fields.remove("named_count"))
    {
        Some((integer(&c[1])?, integer(&c[2])?))
    } else {
        None
    };
    if let Some((columns, rows)) = count {
        if columns == 0 || rows == 0 {
            return Err(Error::invalid("rows and columns must be positive"));
        }
        fields.remove("array");
        if columns > 1 || rows > 1 {
            let [dx, dy] = if let Some(gap) = fields.remove("gap") {
                let [w, h] =
                    span.ok_or_else(|| Error::invalid("image arrays need explicit pitch"))?;
                let [x, y] = pair(gap, true)?;
                let overflow = || Error::invalid("pitch overflow");
                [
                    w.checked_add(x).ok_or_else(overflow)?,
                    h.checked_add(y).ok_or_else(overflow)?,
                ]
            } else if fields.contains_key("pitch_x") || fields.contains_key("pitch_y") {
                [
                    length(take(&mut fields, "pitch_x")?)?,
                    length(take(&mut fields, "pitch_y")?)?,
                ]
            } else {
                pair(take(&mut fields, "pitch")?, false)?
            };
            reference["array"] =
                json!({"columns":columns, "rows":rows, "column_step":[dx,0], "row_step":[0,dy]});
        }
    }
    if let Some(name) = fields.keys().next() {
        return Err(Error::invalid(format!(
            "unused or conflicting prompt field {name}; check array counts and units"
        )));
    }
    Ok(
        json!({"version":1,"name":"MASK","dbu_nm":grid as f64 / 1000.0, "cells":[
            {"name":"TOP","elements":[reference]}, {"name":"PATTERN","elements":[element]}
        ]}),
    )
}
