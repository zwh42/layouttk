//! Queries and edits on cell definitions and placed geometry.
//! Array vectors are expressed in the containing cell, before outer transforms.
pub mod scene;
mod tables;
pub(crate) mod windows;

use crate::{
    Cell, Element, Error, Layer, Layout, PathEnds, Point, Repetition, Result, TextStyle, Transform,
};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

fn invalid_overflow() -> Error {
    Error::invalid("transformed coordinate exceeds the integer DBU range")
}

fn as_point(x: i128, y: i128) -> Result<Point> {
    Ok(Point {
        x: x.try_into().map_err(|_| invalid_overflow())?,
        y: y.try_into().map_err(|_| invalid_overflow())?,
    })
}

// Retain exact cardinal operations even for layout coordinates beyond 2^53.
// With angular/fractional transforms, keep fractional offsets until the final vertex.
#[derive(Clone, Copy)]
enum Position {
    Grid(i128, i128),
    Real(f64, f64),
}

impl Position {
    fn zero() -> Self {
        Self::Grid(0, 0)
    }
    fn point(p: Point) -> Self {
        Self::Grid(p.x as i128, p.y as i128)
    }
    fn real(self) -> Result<(f64, f64)> {
        let (x, y) = match self {
            Self::Grid(x, y) => (x as f64, y as f64),
            Self::Real(x, y) => (x, y),
        };
        if x.abs().max(y.abs()) >= (1u64 << 52) as f64 || !x.is_finite() || !y.is_finite() {
            return Err(Error::unsupported(
                "fractional transform exceeds reliable floating-point DBU precision",
            ));
        }
        Ok((x, y))
    }
    fn add(self, other: Self) -> Result<Self> {
        if let (Self::Grid(x, y), Self::Grid(u, v)) = (self, other) {
            return Ok(Self::Grid(
                x.checked_add(u).ok_or_else(invalid_overflow)?,
                y.checked_add(v).ok_or_else(invalid_overflow)?,
            ));
        }
        let (x, y) = self.real()?;
        let (u, v) = other.real()?;
        Ok(Self::Real(x + u, y + v))
    }
    fn grid(self) -> Result<Point> {
        if let Self::Grid(x, y) = self {
            return as_point(x, y);
        }
        let (x, y) = self.real()?;
        as_point(x.round() as i128, y.round() as i128)
    }
}

fn linear(t: Transform, v: Position) -> Result<Position> {
    let angle = t.angle_deg.rem_euclid(360.0);
    if let Position::Grid(x, y) = v
        && angle % 90.0 == 0.0
        && t.magnification.fract() == 0.0
        && t.magnification <= i64::MAX as f64
    {
        let neg = |n: i128| n.checked_neg().ok_or_else(invalid_overflow);
        let y = if t.reflect_x { neg(y)? } else { y };
        let (x, y) = match angle as u32 {
            0 => (x, y),
            90 => (neg(y)?, x),
            180 => (neg(x)?, neg(y)?),
            _ => (y, neg(x)?),
        };
        let m = t.magnification as i128;
        return Ok(Position::Grid(
            x.checked_mul(m).ok_or_else(invalid_overflow)?,
            y.checked_mul(m).ok_or_else(invalid_overflow)?,
        ));
    }
    let (x, y) = v.real()?;
    let y = if t.reflect_x { -y } else { y };
    let (sin, cos) = match angle {
        0.0 => (0., 1.),
        90.0 => (1., 0.),
        180.0 => (0., -1.),
        270.0 => (-1., 0.),
        _ => angle.to_radians().sin_cos(),
    };
    Ok(Position::Real(
        (cos * x - sin * y) * t.magnification,
        (sin * x + cos * y) * t.magnification,
    ))
}

fn compose(parent: Transform, child: Transform) -> Result<Transform> {
    let transform = Transform {
        angle_deg: (parent.angle_deg
            + if parent.reflect_x {
                -child.angle_deg
            } else {
                child.angle_deg
            })
        .rem_euclid(360.),
        reflect_x: parent.reflect_x ^ child.reflect_x,
        magnification: parent.magnification * child.magnification,
    };
    if !transform.magnification.is_finite()
        || transform.magnification <= 0.
        || !transform.angle_deg.is_finite()
    {
        return Err(Error::invalid("invalid hierarchy transform"));
    }
    Ok(transform)
}

#[derive(Clone, Copy)]
struct Placement {
    origin: Position,
    transform: Transform,
}
impl Placement {
    fn identity() -> Self {
        Self {
            origin: Position::zero(),
            transform: Transform::default(),
        }
    }
    fn map(self, v: Position) -> Result<Position> {
        self.origin.add(linear(self.transform, v)?)
    }
    fn point(self, p: Point) -> Result<Point> {
        self.map(Position::point(p))?.grid()
    }
    fn shifted(self, by: Position) -> Result<Self> {
        Ok(Self {
            origin: self.map(by)?,
            ..self
        })
    }
}

fn length(value: i128, m: f64) -> Result<i128> {
    linear(
        Transform {
            magnification: m,
            ..Transform::default()
        },
        Position::Grid(value, 0),
    )
    .and_then(|v| match v {
        Position::Grid(x, _) => Ok(x),
        _ => Ok(v.real()?.0.round() as i128),
    })
}
fn signed_length(value: i64, m: f64) -> Result<i64> {
    length(value as i128, m)?
        .try_into()
        .map_err(|_| invalid_overflow())
}

fn repeat_count(rep: Option<&Repetition>) -> u64 {
    rep.map_or(1, Repetition::count)
}
fn repeat_offset(rep: Option<&Repetition>, i: u64) -> Position {
    match rep {
        None => Position::zero(),
        Some(Repetition::Offsets(v)) => {
            if i == 0 {
                Position::zero()
            } else {
                Position::point(v[(i - 1) as usize])
            }
        }
        Some(Repetition::Regular(a)) => {
            let (col, row) = (
                (i % u64::from(a.columns)) as i128,
                (i / u64::from(a.columns)) as i128,
            );
            Position::Grid(
                col * i128::from(a.column_step.x) + row * i128::from(a.row_step.x),
                col * i128::from(a.column_step.y) + row * i128::from(a.row_step.y),
            )
        }
    }
}

fn transform_repeat(rep: &mut Repetition, t: Transform) -> Result<()> {
    let map = |p: Point| {
        let result = linear(t, Position::point(p))?;
        if let Position::Real(x, y) = result
            && (x.fract() != 0. || y.fract() != 0.)
        {
            return Err(Error::unsupported(
                "transformed repetition offsets are off-grid; flatten before transforming",
            ));
        }
        result.grid()
    };
    match rep {
        Repetition::Regular(a) => {
            a.column_step = map(a.column_step)?;
            a.row_step = map(a.row_step)?;
        }
        Repetition::Offsets(points) => {
            for p in points {
                *p = map(*p)?;
            }
        }
    }
    Ok(())
}

fn transform_element(e: &mut Element, p: Placement) -> Result<()> {
    match e.unadorned_mut() {
        Element::Circle { center, radius, .. } => {
            *center = p.point(*center)?;
            *radius = length(i128::from(*radius), p.transform.magnification)?
                .try_into()
                .map_err(|_| invalid_overflow())?;
        }
        Element::Polygon { points, .. } => {
            for v in points {
                *v = p.point(*v)?;
            }
        }
        Element::Path { points, width, .. } => {
            for v in points {
                *v = p.point(*v)?;
            }
            *width = signed_length(*width, p.transform.magnification)?;
        }
        Element::ExtendedPath {
            points,
            width,
            absolute_width,
            ends,
            ..
        } => {
            for v in points {
                *v = p.point(*v)?;
            }
            if !*absolute_width {
                *width = signed_length(*width, p.transform.magnification)?;
            }
            if let PathEnds::Explicit { begin, end } = ends {
                *begin = signed_length(*begin, p.transform.magnification)?;
                *end = signed_length(*end, p.transform.magnification)?;
            }
        }
        Element::Text { origin, style, .. } => {
            *origin = p.point(*origin)?;
            if style.is_some() || p.transform != Transform::default() {
                let s = style.get_or_insert(TextStyle {
                    presentation: 0,
                    transform: Transform::default(),
                    path_type: None,
                    width: None,
                });
                if let Some(width) = s.width.as_mut()
                    && *width > 0
                {
                    *width = signed_length(*width, p.transform.magnification)?;
                }
                s.transform = compose(p.transform, s.transform)?;
            }
        }
        Element::Reference {
            origin,
            transform,
            array,
            ..
        } => {
            *origin = p.point(*origin)?;
            *transform = compose(p.transform, *transform)?;
            if let Some(a) = array {
                transform_repeat(a, p.transform)?;
            }
        }
        Element::Repeated { element, array } => {
            transform_element(element, p)?;
            transform_repeat(array, p.transform)?;
        }
        Element::Attributed { .. } => unreachable!("unadorned element"),
    }
    e.validate()
}

fn find_cell<'a>(l: &'a Layout, name: &str) -> Result<&'a Cell> {
    l.cells
        .iter()
        .find(|c| c.name == name)
        .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))
}
fn target_mut(e: &mut Element) -> Option<&mut String> {
    if let Element::Reference { cell, .. } = e.unadorned_mut() {
        Some(cell)
    } else {
        None
    }
}
fn cell_index(l: &Layout) -> HashMap<&str, &Cell> {
    l.cells.iter().map(|c| (c.name.as_str(), c)).collect()
}

/// Behavior when an imported cell already exists in the destination.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum NameConflict {
    Error,
    Rename,
    Replace,
}

/// Name, layer and linking policies for a cross-library edit.
pub struct ImportOptions<'a> {
    pub conflict: NameConflict,
    pub names: &'a BTreeMap<String, String>,
    pub layers: &'a BTreeMap<Layer, Layer>,
    pub text_layers: Option<&'a BTreeMap<Layer, Layer>>,
    pub include_dependencies: bool,
    pub allow_external: bool,
}

impl Layout {
    /// Dependencies in layout order; shared descendants occur only once.
    pub fn dependencies(&self, root: &str, recursive: bool) -> Result<Vec<String>> {
        let root = find_cell(self, root)?;
        let index = cell_index(self);
        let mut todo = vec![root];
        let mut seen = HashSet::new();
        while let Some(parent) = todo.pop() {
            for e in &parent.elements {
                if let Element::Reference { cell, .. } = e.unadorned() {
                    let child = index.get(cell.as_str()).ok_or_else(|| {
                        Error::invalid(format!("missing referenced cell {cell:?}"))
                    })?;
                    if seen.insert(cell.as_str()) && recursive {
                        todo.push(*child);
                    }
                }
            }
        }
        Ok(self
            .cells
            .iter()
            .filter(|c| seen.contains(c.name.as_str()))
            .map(|c| c.name.clone())
            .collect())
    }

    fn orphan_for_definition(&self, name: &str, cell: &Cell) -> Result<Option<usize>> {
        let found = self.orphan_cell_name_index(name);
        if let Some(i) = found {
            let props = &self.table_properties[i].properties;
            if !props.is_empty()
                && !cell.name_properties.is_empty()
                && props != &cell.name_properties
            {
                return Err(Error::invalid(format!(
                    "incompatible OASIS CELLNAME properties on {name:?}"
                )));
            }
        }
        Ok(found)
    }

    /// Copy only the definition. References continue to name the same cells.
    pub fn copy_cell(
        &mut self,
        source: &str,
        name: &str,
        origin: Point,
        transform: Transform,
    ) -> Result<()> {
        if name.is_empty() || self.cells.iter().any(|c| c.name == name) {
            return Err(Error::invalid(format!(
                "empty or duplicate cell name {name:?}"
            )));
        }
        let mut new = find_cell(self, source)?.clone();
        let orphan = self.orphan_for_definition(name, &new)?;
        new.name = name.to_string();
        let placement = Placement {
            origin: Position::point(origin),
            transform: compose(Transform::default(), transform)?,
        };
        for e in &mut new.elements {
            transform_element(e, placement)?;
        }
        self.cells.push(new);
        if let Err(err) = self.validate_references(true) {
            self.cells.pop();
            return Err(err);
        }
        if let Some(i) = orphan {
            let props = self.table_properties.remove(i).properties;
            let added = self.cells.last_mut().expect("added definition");
            if added.name_properties.is_empty() {
                added.name_properties = props;
            }
        }
        Ok(())
    }

    pub fn rename_cell(&mut self, old: &str, new: &str) -> Result<()> {
        self.rename_definition(old, new, true)
    }

    pub fn rename_definition(
        &mut self,
        old: &str,
        new: &str,
        update_references: bool,
    ) -> Result<()> {
        find_cell(self, old)?;
        if old == new {
            return Ok(());
        }
        if new.is_empty() || self.cells.iter().any(|c| c.name == new) {
            return Err(Error::invalid(format!(
                "empty or duplicate cell name {new:?}"
            )));
        }
        let renaming = self
            .cells
            .iter()
            .position(|c| c.name == old)
            .expect("checked cell");
        let orphan = self.orphan_for_definition(new, &self.cells[renaming])?;
        let mut changed = Vec::new();
        if update_references {
            for (ci, c) in self.cells.iter_mut().enumerate() {
                for (ei, e) in c.elements.iter_mut().enumerate() {
                    if let Some(t) = target_mut(e)
                        && t == old
                    {
                        *t = new.into();
                        changed.push((ci, ei));
                    }
                }
            }
        }
        self.cells[renaming].name = new.into();
        // A previously external reference to the new name can become a cycle.
        if let Err(err) = self.validate_references(true) {
            self.cells[renaming].name = old.into();
            for (ci, ei) in changed {
                *target_mut(&mut self.cells[ci].elements[ei]).expect("changed reference") =
                    old.into();
            }
            return Err(err);
        }
        if let Some(i) = orphan {
            let props = self.table_properties.remove(i).properties;
            if self.cells[renaming].name_properties.is_empty() {
                self.cells[renaming].name_properties = props;
            }
        }
        Ok(())
    }

    /// Replace all matching references atomically, including cycle checks.
    pub fn replace_references(&mut self, old: &str, new: &str) -> Result<usize> {
        self.retarget_references(old, new, false)
    }

    pub fn retarget_references(
        &mut self,
        old: &str,
        new: &str,
        allow_external: bool,
    ) -> Result<usize> {
        if new.is_empty() {
            return Err(Error::invalid("empty reference target name"));
        }
        if !allow_external {
            find_cell(self, new)?;
        }
        let mut changed = Vec::new();
        for (ci, c) in self.cells.iter_mut().enumerate() {
            for (ei, e) in c.elements.iter_mut().enumerate() {
                if let Some(t) = target_mut(e)
                    && t == old
                {
                    *t = new.into();
                    changed.push((ci, ei));
                }
            }
        }
        if let Err(error) = self.validate_references(allow_external) {
            for (ci, ei) in changed {
                *target_mut(&mut self.cells[ci].elements[ei]).expect("changed reference") =
                    old.into();
            }
            return Err(error);
        }
        Ok(changed.len())
    }

    /// By default a referenced cell cannot be deleted.
    pub fn remove_cell(&mut self, name: &str, remove_references: bool) -> Result<()> {
        self.remove_definition(name, remove_references, false)
    }

    pub fn remove_definition(
        &mut self,
        name: &str,
        remove_references: bool,
        allow_external: bool,
    ) -> Result<()> {
        find_cell(self, name)?;
        let refers =
            |e: &Element| matches!(e.unadorned(),Element::Reference{cell,..} if cell==name);
        if !remove_references
            && !allow_external
            && self.cells.iter().any(|c| c.elements.iter().any(refers))
        {
            return Err(Error::invalid(format!("cell {name:?} is still referenced")));
        }
        self.cells.retain(|c| c.name != name);
        if remove_references {
            for c in &mut self.cells {
                c.elements.retain(|e| !refers(e));
            }
        }
        Ok(())
    }

    /// Copy a closure without rewriting units or requiring a caller-specified mapping.
    pub fn import_cells(
        &mut self,
        source: &Layout,
        roots: &[String],
        rename_conflicts: bool,
    ) -> Result<BTreeMap<String, String>> {
        let conflict = if rename_conflicts {
            NameConflict::Rename
        } else {
            NameConflict::Error
        };
        self.import_definitions(source, roots, conflict, &BTreeMap::new(), &BTreeMap::new())
    }

    /// Import selected roots, preserving all references to each renamed definition.
    /// Replacing a definition keeps its name and updates the target seen by existing callers.
    pub fn import_definitions(
        &mut self,
        source: &Layout,
        roots: &[String],
        conflict: NameConflict,
        aliases: &BTreeMap<String, String>,
        layers: &BTreeMap<Layer, Layer>,
    ) -> Result<BTreeMap<String, String>> {
        self.import_selection(
            source,
            roots,
            ImportOptions {
                conflict,
                names: aliases,
                layers,
                text_layers: None,
                include_dependencies: true,
                allow_external: false,
            },
        )
    }

    /// Import a closure or link selected definitions to cells already available at the destination.
    pub fn import_selection(
        &mut self,
        source: &Layout,
        roots: &[String],
        options: ImportOptions<'_>,
    ) -> Result<BTreeMap<String, String>> {
        let ImportOptions {
            conflict,
            names: aliases,
            layers,
            text_layers,
            include_dependencies,
            allow_external,
        } = options;
        if self.dbu_meters != source.dbu_meters {
            return Err(Error::invalid(
                "import requires matching database units; specify an appropriate regrid factor",
            ));
        }
        let mut subset = source.select_cells(
            roots,
            include_dependencies,
            allow_external || !include_dependencies,
        )?;
        let used: BTreeSet<_> = self.cells.iter().map(|c| c.name.clone()).collect();
        let mut desired = BTreeSet::new();
        let mut names = BTreeMap::new();
        for c in &subset.cells {
            let n = aliases.get(&c.name).unwrap_or(&c.name);
            if n.is_empty() || !desired.insert(n.clone()) {
                return Err(Error::invalid(format!(
                    "empty or duplicate mapped name {n:?}"
                )));
            }
            names.insert(c.name.clone(), n.clone());
        }
        if let Some(n) = aliases.keys().find(|n| !names.contains_key(*n)) {
            return Err(Error::invalid(format!(
                "name map contains unselected cell {n:?}"
            )));
        }
        let mut reserved = used.union(&desired).cloned().collect::<BTreeSet<_>>();
        for dest in names.values_mut().filter(|n| used.contains(n.as_str())) {
            match conflict {
                NameConflict::Error => {
                    return Err(Error::invalid(format!("cell name conflict {dest:?}")));
                }
                NameConflict::Replace => {}
                NameConflict::Rename => {
                    for n in 1.. {
                        let unique = format!("{dest}_{n}");
                        if reserved.insert(unique.clone()) {
                            *dest = unique;
                            break;
                        }
                    }
                }
            }
        }
        subset.remap_tags(layers, text_layers, None)?;
        let external_names = if subset
            .table_properties
            .iter()
            .any(|t| matches!(t.entry, crate::TableEntry::CellName(_)))
        {
            subset
                .external_references()
                .into_iter()
                .map(str::to_owned)
                .collect()
        } else {
            Vec::new()
        };
        for c in &mut subset.cells {
            c.name = names[&c.name].clone();
            for t in c.elements.iter_mut().filter_map(target_mut) {
                if let Some(n) = names.get(t) {
                    *t = n.clone();
                }
            }
        }
        if !include_dependencies || allow_external || !self.external_references().is_empty() {
            // Link the proposed definitions before editing any metadata. Only the
            // reference graph is needed, so avoid cloning any polygon vertices.
            let imported: HashSet<_> = subset.cells.iter().map(|c| &c.name).collect();
            let mut graph = Self::new("", self.dbu_meters)?;
            for c in self
                .cells
                .iter()
                .filter(|c| !imported.contains(&c.name))
                .chain(&subset.cells)
            {
                let references = c
                    .elements
                    .iter()
                    .filter_map(|e| {
                        if let Element::Reference { cell, .. } = e.unadorned() {
                            Some(Element::Reference {
                                cell: cell.clone(),
                                origin: Point { x: 0, y: 0 },
                                transform: Transform::default(),
                                array: None,
                            })
                        } else {
                            None
                        }
                    })
                    .collect();
                graph.cells.push(Cell {
                    name: c.name.clone(),
                    elements: references,
                    properties: vec![],
                    name_properties: vec![],
                });
            }
            graph.validate_references(allow_external)?;
        }
        tables::merge(self, &mut subset, &external_names)?;
        if conflict == NameConflict::Replace {
            let idx: BTreeMap<_, _> = self
                .cells
                .iter()
                .enumerate()
                .map(|(i, c)| (c.name.clone(), i))
                .collect();
            for c in subset.cells {
                if let Some(i) = idx.get(&c.name) {
                    self.cells[*i] = c;
                } else {
                    self.cells.push(c);
                }
            }
        } else {
            self.cells.extend(subset.cells);
        }
        Ok(names)
    }
    /// Remap elements atomically by their original (layer, datatype/texttype) pair.
    pub fn remap_layers(
        &mut self,
        mapping: &BTreeMap<Layer, Layer>,
        cells: Option<&BTreeSet<String>>,
    ) -> Result<usize> {
        self.remap_tags(mapping, None, cells)
    }

    pub fn remap_tags(
        &mut self,
        mapping: &BTreeMap<Layer, Layer>,
        text_mapping: Option<&BTreeMap<Layer, Layer>>,
        cells: Option<&BTreeSet<String>>,
    ) -> Result<usize> {
        if let Some(names) = cells {
            for name in names {
                find_cell(self, name)?;
            }
        }
        fn apply(
            e: &mut Element,
            mapping: &BTreeMap<Layer, Layer>,
            text: Option<&BTreeMap<Layer, Layer>>,
        ) -> usize {
            let (tag, map) = match e.unadorned_mut() {
                Element::Circle { layer, .. }
                | Element::Path { layer, .. }
                | Element::ExtendedPath { layer, .. }
                | Element::Polygon { layer, .. } => (layer, mapping),
                Element::Text { layer, .. } => (layer, text.unwrap_or(mapping)),
                Element::Repeated { element, .. } => return apply(element, mapping, text),
                _ => return 0,
            };
            let Some(new) = map.get(tag) else {
                return 0;
            };
            *tag = *new;
            1
        }
        Ok(self
            .cells
            .iter_mut()
            .filter(|c| cells.is_none_or(|s| s.contains(&c.name)))
            .flat_map(|c| &mut c.elements)
            .map(|e| apply(e, mapping, text_mapping))
            .sum())
    }
}

enum Visit<'a> {
    Cell(&'a [Element], Placement, Option<usize>),
    Instances(&'a Element, Placement, Option<usize>, u64),
}

/// A transformed material occurrence and its source record in the original layout.
/// Both indices are zero-based. Repeated occurrences may share both indices.
#[derive(Debug)]
pub struct PlacedShape {
    pub cell: usize,
    pub element: usize,
    pub shape: Element,
}

struct ShapeBudget {
    vertices: usize,
    records: usize,
}

/// Upper bound on emitted elements and expanded array/reference instances per query.
pub const DEFAULT_EXPANSION_LIMIT: usize = 1_000_000;

impl Layout {
    /// Return placed objects in the root coordinate system. At the depth boundary
    /// references remain compact. A depth of zero returns direct cell contents,
    /// expanding repeated geometry. Attribute-bearing placements may only be
    /// discarded by an explicit request.
    pub fn placed_elements(
        &self,
        root: &str,
        depth: Option<usize>,
        limit: usize,
        strict_placements: bool,
    ) -> Result<Vec<Element>> {
        self.place_with_text_style(root, depth, limit, strict_placements, true)
    }

    pub fn place_with_text_style(
        &self,
        root: &str,
        depth: Option<usize>,
        limit: usize,
        strict_placements: bool,
        transform_labels: bool,
    ) -> Result<Vec<Element>> {
        self.validate()?;
        let cells = cell_index(self);
        let root = find_cell(self, root)?;
        let mut stack = vec![Visit::Cell(&root.elements, Placement::identity(), depth)];
        let mut expanded = 0usize;
        let mut output = Vec::new();
        while let Some(task) = stack.pop() {
            match task {
                Visit::Cell(elements, placement, depth) => {
                    if let Some((e, rest)) = elements.split_first() {
                        stack.push(Visit::Cell(rest, placement, depth));
                        stack.push(Visit::Instances(e, placement, depth, 0));
                    }
                }
                Visit::Instances(e, placement, depth, i) => {
                    let (rep, expands_ref) = match e.unadorned() {
                        Element::Reference { array, .. } if depth != Some(0) => {
                            (array.as_ref(), true)
                        }
                        Element::Repeated { array, .. } => (Some(array), false),
                        _ => (None, false),
                    };
                    let count = repeat_count(rep);
                    if expands_ref || rep.is_some() {
                        if count - i > (limit - expanded) as u64 {
                            return Err(Error::invalid(format!(
                                "hierarchy expansion exceeds limit {limit}"
                            )));
                        }
                        expanded += 1;
                    }
                    if i + 1 < count {
                        stack.push(Visit::Instances(e, placement, depth, i + 1));
                    }
                    let offset = repeat_offset(rep, i);
                    if expands_ref
                        && let Element::Reference {
                            cell,
                            origin,
                            transform,
                            ..
                        } = e.unadorned()
                    {
                        if strict_placements && !e.properties().is_empty() {
                            return Err(Error::unsupported(
                                "flatten would discard reference properties; explicitly allow their removal",
                            ));
                        }
                        let child = Placement {
                            origin: placement.map(offset.add(Position::point(*origin))?)?,
                            transform: compose(placement.transform, *transform)?,
                        };
                        stack.push(Visit::Cell(
                            &cells[cell.as_str()].elements,
                            child,
                            depth.map(|d| d - 1),
                        ));
                    } else {
                        if output.len() == limit {
                            return Err(Error::invalid(format!(
                                "hierarchy output exceeds limit {limit}"
                            )));
                        }
                        let mut value = match e.unadorned() {
                            Element::Repeated { element, .. } => element
                                .as_ref()
                                .clone()
                                .with_properties(e.properties().to_vec()),
                            _ => e.clone(),
                        };
                        let p = placement.shifted(offset)?;
                        if let Element::Text { origin, .. } = value.unadorned_mut()
                            && !transform_labels
                        {
                            *origin = p.point(*origin)?;
                        } else {
                            transform_element(&mut value, p)?;
                        }
                        output.push(value);
                    }
                }
            }
        }
        Ok(output)
    }

    /// Return placed material elements matching an optional layer, pruning subtrees and
    /// repeated elements that contain no matching material before expanding arrays.
    pub fn placed_shapes(
        &self,
        root: &str,
        depth: Option<usize>,
        layer: Option<Layer>,
        limit: usize,
    ) -> Result<Vec<Element>> {
        self.map_placed_shapes(
            root,
            depth,
            layer,
            limit,
            ShapeBudget {
                vertices: usize::MAX,
                records: usize::MAX,
            },
            |_, _, shape| shape,
        )
    }

    /// Resolve material on one layer in root DBU, preserving the definition
    /// and record index for each shape. The order matches `placed_shapes`.
    /// Limit emitted shapes and expanded instances separately to `limit`.
    /// Bound visited cell records and count polygon vertices, path joints and
    /// circle centers before cloning the next occurrence. Fail without partial output.
    pub fn placed_shapes_with_sources(
        &self,
        root: &str,
        layer: Layer,
        limit: usize,
        vertex_limit: usize,
        record_limit: usize,
    ) -> Result<Vec<PlacedShape>> {
        self.map_placed_shapes(
            root,
            None,
            Some(layer),
            limit,
            ShapeBudget {
                vertices: vertex_limit,
                records: record_limit,
            },
            |cell, element, shape| PlacedShape {
                cell,
                element,
                shape,
            },
        )
    }

    fn map_placed_shapes<T>(
        &self,
        root: &str,
        depth: Option<usize>,
        layer: Option<Layer>,
        limit: usize,
        mut budget: ShapeBudget,
        map: impl Fn(usize, usize, Element) -> T,
    ) -> Result<Vec<T>> {
        self.validate()?;
        let n = self.cells.len();
        let index: HashMap<_, _> = self
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| (c.name.as_str(), i))
            .collect();
        let root_idx = *index
            .get(root)
            .ok_or_else(|| Error::invalid(format!("unknown cell {root:?}")))?;
        let matches_shape = |e: &Element| -> bool {
            let inner = match e.unadorned() {
                Element::Repeated { element, .. } => element.unadorned(),
                other => other,
            };
            matches!(
                inner,
                Element::Polygon { .. }
                    | Element::Path { .. }
                    | Element::ExtendedPath { .. }
                    | Element::Circle { .. }
            ) && layer.is_none_or(|l| inner.layer() == Some(l))
        };
        // Bottom-up reachability of matching material across the validated acyclic graph.
        let mut parents = vec![Vec::new(); n];
        let mut pending = vec![0usize; n];
        let mut has_material = vec![false; n];
        for (ci, cell) in self.cells.iter().enumerate() {
            for e in &cell.elements {
                if let Element::Reference { cell: target, .. } = e.unadorned() {
                    let ti = index[target.as_str()];
                    parents[ti].push(ci);
                    pending[ci] += 1;
                } else if matches_shape(e) {
                    has_material[ci] = true;
                }
            }
        }
        let mut queue: std::collections::VecDeque<_> =
            (0..n).filter(|&i| pending[i] == 0).collect();
        while let Some(ci) = queue.pop_front() {
            let mat = has_material[ci];
            for &parent in &parents[ci] {
                if mat {
                    has_material[parent] = true;
                }
                pending[parent] -= 1;
                if pending[parent] == 0 {
                    queue.push_back(parent);
                }
            }
        }
        if !has_material[root_idx] {
            return Ok(Vec::new());
        }

        // Keep source indices on the work stack, not in attributes copied
        // onto every placed shape. Only matching material is transformed.
        let mut stack = vec![(
            root_idx,
            0,
            Visit::Cell(&self.cells[root_idx].elements, Placement::identity(), depth),
        )];
        let mut expanded = 0usize;
        let mut output = Vec::new();
        while let Some((ci, ei, task)) = stack.pop() {
            match task {
                Visit::Cell(elements, placement, depth) => {
                    if let Some((e, rest)) = elements.split_first() {
                        budget.records = budget.records.checked_sub(1).ok_or_else(|| {
                            Error::invalid("hierarchy record visit limit exceeded")
                        })?;
                        stack.push((ci, ei + 1, Visit::Cell(rest, placement, depth)));
                        match e.unadorned() {
                            Element::Reference { cell, .. } => {
                                if depth != Some(0) && has_material[index[cell.as_str()]] {
                                    stack.push((ci, ei, Visit::Instances(e, placement, depth, 0)));
                                }
                            }
                            _ if matches_shape(e) => {
                                stack.push((ci, ei, Visit::Instances(e, placement, depth, 0)));
                            }
                            _ => {}
                        }
                    }
                }
                Visit::Instances(e, placement, depth, i) => {
                    let (rep, expands_ref) = match e.unadorned() {
                        Element::Reference { array, .. } if depth != Some(0) => {
                            (array.as_ref(), true)
                        }
                        Element::Repeated { array, .. } => (Some(array), false),
                        _ => (None, false),
                    };
                    let count = repeat_count(rep);
                    if expands_ref || rep.is_some() {
                        if count - i > (limit - expanded) as u64 {
                            return Err(Error::invalid(format!(
                                "hierarchy expansion exceeds limit {limit}"
                            )));
                        }
                        expanded += 1;
                    }
                    if i + 1 < count {
                        stack.push((ci, ei, Visit::Instances(e, placement, depth, i + 1)));
                    }
                    let offset = repeat_offset(rep, i);
                    if expands_ref
                        && let Element::Reference {
                            cell,
                            origin,
                            transform,
                            ..
                        } = e.unadorned()
                    {
                        let child = Placement {
                            origin: placement.map(offset.add(Position::point(*origin))?)?,
                            transform: compose(placement.transform, *transform)?,
                        };
                        let target = index[cell.as_str()];
                        stack.push((
                            target,
                            0,
                            Visit::Cell(&self.cells[target].elements, child, depth.map(|d| d - 1)),
                        ));
                    } else {
                        if output.len() == limit {
                            return Err(Error::invalid(format!(
                                "hierarchy output exceeds limit {limit}"
                            )));
                        }
                        let source = match e.unadorned() {
                            Element::Repeated { element, .. } => element.as_ref(),
                            other => other,
                        };
                        let cost = match source {
                            Element::Polygon { points, .. }
                            | Element::Path { points, .. }
                            | Element::ExtendedPath { points, .. } => points.len(),
                            _ => 1,
                        };
                        budget.vertices = budget
                            .vertices
                            .checked_sub(cost)
                            .ok_or_else(|| Error::invalid("hierarchy vertex limit exceeded"))?;
                        let mut value = source.clone();
                        let p = placement.shifted(offset)?;
                        transform_element(&mut value, p)?;
                        output.push(map(ci, ei, value));
                    }
                }
            }
        }
        Ok(output)
    }

    /// Materialize placements atomically. Other definitions and callers are retained.
    pub fn flatten_cell(
        &mut self,
        name: &str,
        depth: Option<usize>,
        limit: usize,
        discard_reference_properties: bool,
    ) -> Result<()> {
        let elements = self.placed_elements(name, depth, limit, !discard_reference_properties)?;
        self.cells
            .iter_mut()
            .find(|c| c.name == name)
            .expect("validated root")
            .elements = elements;
        Ok(())
    }

    /// Remove original snapshot indices in one transaction.
    pub fn remove_elements(&mut self, name: &str, indices: &BTreeSet<usize>) -> Result<usize> {
        let c = self
            .cells
            .iter_mut()
            .find(|c| c.name == name)
            .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))?;
        if indices.last().is_some_and(|n| *n >= c.elements.len()) {
            return Err(Error::invalid("cell element index out of range"));
        }
        let mut i = 0;
        c.elements.retain(|_| {
            let keep = !indices.contains(&i);
            i += 1;
            keep
        });
        Ok(indices.len())
    }
}

impl Layout {
    /// Duplicate or replace selected direct elements under an affine placement.
    pub fn transform_elements(
        &mut self,
        source: &str,
        target: &str,
        indices: &BTreeSet<usize>,
        origin: Point,
        transform: Transform,
        replace: bool,
    ) -> Result<()> {
        if replace && source != target {
            return Err(Error::invalid(
                "in-place transforms require the same source and target cell",
            ));
        }
        let cell = find_cell(self, source)?;
        find_cell(self, target)?;
        let placement = Placement {
            origin: Position::point(origin),
            transform: compose(Transform::default(), transform)?,
        };
        let mut output = Vec::new();
        for &idx in indices {
            let mut e = cell
                .elements
                .get(idx)
                .ok_or_else(|| Error::invalid("cell element index out of range"))?
                .clone();
            transform_element(&mut e, placement)?;
            output.push(e);
        }
        if !replace
            && source != target
            && output
                .iter()
                .any(|e| matches!(e.unadorned(), Element::Reference { .. }))
        {
            let mut candidate = self.clone();
            candidate
                .cells
                .iter_mut()
                .find(|c| c.name == target)
                .unwrap()
                .elements
                .extend(output);
            candidate.validate()?;
            *self = candidate;
        } else {
            let dest = self.cells.iter_mut().find(|c| c.name == target).unwrap();
            if replace {
                for (&i, e) in indices.iter().zip(output) {
                    dest.elements[i] = e;
                }
            } else {
                dest.elements.extend(output);
            }
        }
        Ok(())
    }
}

fn outline(e: &Element, tolerance: f64) -> Result<Vec<Point>> {
    use crate::paths::{self, Cap, Join, StrokeStyle, Vec2};
    let (points, width, ends) = match e.unadorned() {
        Element::Polygon { points, .. } => return Ok(points.clone()),
        Element::Circle { center, radius, .. } => {
            if *radius == 0 {
                return Ok(Vec::new());
            }
            return crate::geometry::ellipse(*center, *radius as f64, *radius as f64, tolerance);
        }
        Element::Path { points, width, .. } => (points, *width, PathEnds::Flush),
        Element::ExtendedPath {
            points,
            width,
            ends,
            ..
        } => (points, *width, *ends),
        _ => return Ok(Vec::new()),
    };
    if width == 0 {
        return Ok(Vec::new());
    }
    let origin = points[0];
    let line = points
        .iter()
        .map(|p| {
            let (x, y) = Position::Grid(
                i128::from(p.x) - i128::from(origin.x),
                i128::from(p.y) - i128::from(origin.y),
            )
            .real()?;
            Ok(Vec2::new(x, y))
        })
        .collect::<Result<Vec<_>>>()?;
    let cap = match ends {
        PathEnds::Flush => Cap::Flush,
        PathEnds::Round => Cap::Round,
        PathEnds::HalfWidth => Cap::Extended,
        PathEnds::Explicit { begin, end } => Cap::Custom(begin as f64, end as f64),
    };
    let style = StrokeStyle {
        join: Join::Natural,
        cap,
        tolerance,
        miter_limit: 4.,
    };
    let points = paths::stroke(
        &line,
        &vec![width as f64; line.len()],
        &vec![0.; line.len()],
        style,
    )?;
    points
        .into_iter()
        .map(|v| Position::point(origin).add(Position::point(v))?.grid())
        .collect()
}

fn ring_area(points: &[Point]) -> f64 {
    let Some(o) = points.first() else { return 0. };
    let local = |p: Point| {
        (
            (i128::from(p.x) - i128::from(o.x)) as f64,
            (i128::from(p.y) - i128::from(o.y)) as f64,
        )
    };
    let sum: f64 = points
        .windows(2)
        .map(|pair| {
            let (x, y) = local(pair[0]);
            let (u, v) = local(pair[1]);
            x * v - y * u
        })
        .sum();
    sum.abs() / 2.
}

/// Grid polygon approximation of a stored polygon, path or circle.
pub fn element_outline(e: &Element, tolerance: f64) -> Result<Vec<Point>> {
    if !tolerance.is_finite() || tolerance <= 0. {
        return Err(Error::invalid("tolerance must be positive and finite"));
    }
    outline(e, tolerance)
}

#[derive(Default)]
struct Metrics {
    areas: BTreeMap<Layer, f64>,
    bounds: Option<(Point, Point)>,
}

impl Metrics {
    fn include(&mut self, p: Point) {
        let (lo, hi) = self.bounds.get_or_insert((p, p));
        lo.x = lo.x.min(p.x);
        lo.y = lo.y.min(p.y);
        hi.x = hi.x.max(p.x);
        hi.y = hi.y.max(p.y);
    }

    fn from_shape(e: &Element, tolerance: f64) -> Result<Self> {
        let mut result = Self::default();
        let area = match e.unadorned() {
            Element::Circle { center, radius, .. } => {
                let (x, y, r) = (
                    i128::from(center.x),
                    i128::from(center.y),
                    i128::from(*radius),
                );
                result.include(as_point(x - r, y - r)?);
                result.include(as_point(x + r, y + r)?);
                std::f64::consts::PI * (*radius as f64).powi(2)
            }
            Element::Polygon { points, .. } => {
                for &p in points {
                    result.include(p);
                }
                ring_area(points)
            }
            Element::Path { .. } | Element::ExtendedPath { .. } => {
                let points = element_outline(e, tolerance)?;
                for &p in &points {
                    result.include(p);
                }
                ring_area(&points)
            }
            _ => return Ok(result),
        };
        result.areas.insert(e.layer().unwrap(), area);
        Ok(result)
    }

    // A quarter-turn with unit scale preserves both object area and tight AABBs.
    fn merge(&mut self, child: &Metrics, p: Placement, rep: Option<&Repetition>) -> Result<()> {
        let count = repeat_count(rep);
        for (l, a) in &child.areas {
            *self.areas.entry(*l).or_default() += a * (count as f64);
        }
        if let Some((lo, hi)) = child.bounds {
            let a = p.point(lo)?;
            let b = p.point(hi)?;
            let (xmin, xmax) = (i128::from(a.x.min(b.x)), i128::from(a.x.max(b.x)));
            let (ymin, ymax) = (i128::from(a.y.min(b.y)), i128::from(a.y.max(b.y)));
            let bounds = |v: i64, w: i64, n: u32, m: u32| {
                let d = i128::from(v) * i128::from(n - 1);
                let e = i128::from(w) * i128::from(m - 1);
                (d.min(0) + e.min(0), d.max(0) + e.max(0))
            };
            let ((lx, hx), (ly, hy)) = match rep {
                None => ((0, 0), (0, 0)),
                Some(Repetition::Regular(a)) => (
                    bounds(a.column_step.x, a.row_step.x, a.columns, a.rows),
                    bounds(a.column_step.y, a.row_step.y, a.columns, a.rows),
                ),
                Some(Repetition::Offsets(v)) => {
                    let mut x = (0, 0);
                    let mut y = (0, 0);
                    for p in v {
                        x.0 = x.0.min(i128::from(p.x));
                        x.1 = x.1.max(i128::from(p.x));
                        y.0 = y.0.min(i128::from(p.y));
                        y.1 = y.1.max(i128::from(p.y));
                    }
                    (x, y)
                }
            };
            self.include(as_point(xmin + lx, ymin + ly)?);
            self.include(as_point(xmax + hx, ymax + hy)?);
        }
        Ok(())
    }
}

impl Layout {
    fn metrics(
        &self,
        root: &str,
        depth: Option<usize>,
        limit: usize,
        tolerance: f64,
    ) -> Result<Metrics> {
        self.validate()?;
        if !tolerance.is_finite() || tolerance <= 0. {
            return Err(Error::invalid(
                "outline tolerance must be positive and finite",
            ));
        }
        let cells = cell_index(self);
        let root = find_cell(self, root)?.name.as_str();
        let root_depth = depth;
        let mut stack = vec![(root, depth, false)];
        let mut done: HashMap<(&str, Option<usize>), Metrics> = HashMap::new();
        while let Some((name, depth, visited)) = stack.pop() {
            if done.contains_key(&(name, depth)) {
                continue;
            }
            let elements = &cells[name].elements;
            if !visited {
                stack.push((name, depth, true));
                if depth != Some(0) {
                    for e in elements {
                        if let Element::Reference {
                            cell, transform, ..
                        } = e.unadorned()
                        {
                            if transform.angle_deg % 90. != 0. || transform.magnification != 1. {
                                // Arbitrary rotations can make an AABB loose; compare actual placed vertices.
                                let mut result = Metrics::default();
                                for e in self.placed_elements(root, root_depth, limit, false)? {
                                    result.merge(
                                        &Metrics::from_shape(&e, tolerance)?,
                                        Placement::identity(),
                                        None,
                                    )?;
                                }
                                return Ok(result);
                            }
                            stack.push((cell, depth.map(|d| d - 1), false));
                        }
                    }
                }
                continue;
            }
            let mut result = Metrics::default();
            for e in elements {
                match e.unadorned() {
                    Element::Reference {
                        cell,
                        transform,
                        origin,
                        array,
                    } if depth != Some(0) => {
                        let child = &done[&(cell.as_str(), depth.map(|d| d - 1))];
                        result.merge(
                            child,
                            Placement {
                                origin: Position::point(*origin),
                                transform: *transform,
                            },
                            array.as_ref(),
                        )?;
                    }
                    Element::Repeated { element, array } => result.merge(
                        &Metrics::from_shape(element, tolerance)?,
                        Placement::identity(),
                        Some(array),
                    )?,
                    _ => result.merge(
                        &Metrics::from_shape(e, tolerance)?,
                        Placement::identity(),
                        None,
                    )?,
                }
            }
            done.insert((name, depth), result);
        }
        Ok(done.remove(&(root, depth)).unwrap())
    }

    /// Sum of areas in square DBU by layer. Overlaps count separately. Compact arrays
    /// with cardinal, unit-scale placement hierarchies are measured without expansion.
    pub fn area_by_layer(
        &self,
        root: &str,
        depth: Option<usize>,
        limit: usize,
        tolerance: f64,
    ) -> Result<BTreeMap<Layer, f64>> {
        Ok(self.metrics(root, depth, limit, tolerance)?.areas)
    }
    /// Bounds of resolved geometry. Text contributes no area or bounds.
    pub fn bounds_in(
        &self,
        root: &str,
        depth: Option<usize>,
        limit: usize,
        tolerance: f64,
    ) -> Result<Option<(Point, Point)>> {
        Ok(self.metrics(root, depth, limit, tolerance)?.bounds)
    }
}

impl Layout {
    /// Inspect one direct cell placement in the same coordinate system as its parent.
    pub fn reference_layout(&self, parent: &str, index: usize) -> Result<Self> {
        self.validate()?;
        let c = find_cell(self, parent)?;
        let e = c
            .elements
            .get(index)
            .ok_or_else(|| Error::invalid("cell element index out of range"))?;
        let Element::Reference { .. } = e.unadorned() else {
            return Err(Error::invalid("selected element is not a reference"));
        };
        self.extract_elements(parent, &BTreeSet::from([index]))
    }

    /// Return a layout containing only the selected parent elements and their reference closure.
    pub fn extract_elements(&self, parent: &str, indices: &BTreeSet<usize>) -> Result<Self> {
        let cell = find_cell(self, parent)?;
        let mut roots = Vec::new();
        let mut elements = Vec::new();
        for &i in indices {
            let e = cell
                .elements
                .get(i)
                .ok_or_else(|| Error::invalid("cell element index out of range"))?;
            if let Element::Reference { cell, .. } = e.unadorned() {
                roots.push(cell.clone());
            }
            elements.push(e.clone());
        }
        let mut out = self.extract_cells(&roots)?;
        if out.cells.iter().any(|c| c.name == parent) {
            return Err(Error::invalid(
                "selected reference belongs to a cyclic hierarchy",
            ));
        }
        out.cells.push(Cell {
            name: cell.name.clone(),
            elements,
            properties: cell.properties.clone(),
            name_properties: cell.name_properties.clone(),
        });
        out.validate()?;
        Ok(out)
    }

    /// Extract multiple roots and their shared dependencies, preserving file metadata.
    pub fn extract_cells(&self, roots: &[String]) -> Result<Self> {
        self.select_cells(roots, true, false)
    }

    pub fn select_cells(
        &self,
        roots: &[String],
        include_dependencies: bool,
        allow_external: bool,
    ) -> Result<Self> {
        let index = cell_index(self);
        for root in roots {
            if !index.contains_key(root.as_str()) {
                return Err(Error::invalid(format!("unknown cell {root:?}")));
            }
        }
        let mut names = HashSet::new();
        let mut todo = roots.iter().map(String::as_str).collect::<Vec<_>>();
        while let Some(name) = todo.pop() {
            let cell = index
                .get(name)
                .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))?;
            if !names.insert(cell.name.as_str()) {
                continue;
            }
            if include_dependencies {
                for e in &cell.elements {
                    if let Element::Reference { cell, .. } = e.unadorned()
                        && (!allow_external || index.contains_key(cell.as_str()))
                    {
                        todo.push(cell);
                    }
                }
            }
        }
        let cells = self
            .cells
            .iter()
            .filter(|c| names.contains(c.name.as_str()))
            .cloned()
            .collect();
        let out = Self {
            name: self.name.clone(),
            dbu_meters: self.dbu_meters,
            cells,
            properties: self.properties.clone(),
            layer_names: self.layer_names.clone(),
            table_properties: self.table_properties.clone(),
        };
        out.validate_references(allow_external)?;
        Ok(out)
    }

    /// Distinct tags without expanding repetitions or copying the geometry to the caller.
    pub fn tags_at_depth(
        &self,
        root: &str,
        depth: Option<usize>,
        text: Option<bool>,
    ) -> Result<BTreeSet<Layer>> {
        use std::collections::VecDeque;
        let index = cell_index(self);
        let mut queue = VecDeque::from([(find_cell(self, root)?, 0)]);
        let mut seen = HashSet::new();
        let mut tags = BTreeSet::new();
        while let Some((c, level)) = queue.pop_front() {
            if !seen.insert(c.name.as_str()) {
                continue;
            }
            for e in &c.elements {
                let e = match e.unadorned() {
                    Element::Repeated { element, .. } => element.unadorned(),
                    other => other,
                };
                match e {
                    Element::Reference { cell, .. } if depth.is_none_or(|d| level < d) => {
                        let child = index
                            .get(cell.as_str())
                            .ok_or_else(|| Error::invalid(format!("unknown cell {cell:?}")))?;
                        queue.push_back((*child, level + 1));
                    }
                    _ if text.is_none_or(|t| t == matches!(e, Element::Text { .. })) => {
                        if let Some(l) = e.layer() {
                            tags.insert(l);
                        }
                    }
                    _ => {}
                }
            }
        }
        Ok(tags)
    }

    /// At a depth boundary, replace each remaining placed instance with its
    /// child's local AABB transformed into the root frame (possibly rotated).
    pub fn reference_boxes(
        &self,
        root: &str,
        depth: usize,
        limit: usize,
        tolerance: f64,
    ) -> Result<Vec<(String, Vec<Point>)>> {
        let mut cached = HashMap::new();
        let mut boxes = Vec::new();
        for e in self.placed_elements(root, Some(depth), limit, false)? {
            if let Element::Reference {
                cell,
                origin,
                transform,
                array,
            } = e.unadorned()
            {
                let bbox = if let Some(b) = cached.get(cell) {
                    *b
                } else {
                    let b = self.bounds_in(cell, None, limit, tolerance)?;
                    cached.insert(cell.clone(), b);
                    b
                };
                if let Some((lo, hi)) = bbox {
                    let count = repeat_count(array.as_ref());
                    if count > (limit - boxes.len()) as u64 {
                        return Err(Error::invalid("reference box expansion exceeds limit"));
                    }
                    let corners = [
                        lo,
                        Point { x: lo.x, y: hi.y },
                        hi,
                        Point { x: hi.x, y: lo.y },
                    ];
                    for i in 0..count {
                        let pos = Position::point(*origin).add(repeat_offset(array.as_ref(), i))?;
                        let p = Placement {
                            origin: pos,
                            transform: *transform,
                        };
                        boxes.push((
                            cell.clone(),
                            corners
                                .iter()
                                .map(|&c| p.point(c))
                                .collect::<Result<Vec<_>>>()?,
                        ));
                    }
                }
            }
        }
        Ok(boxes)
    }
}

#[cfg(test)]
mod placed_source_tests {
    use super::*;

    #[test]
    fn source_indices_include_unselected_records_and_limits_precede_clones() {
        let mut layout = Layout::new("SOURCE", 1e-9).unwrap();
        let layer = Layer {
            number: 1,
            datatype: 0,
        };
        layout
            .add_cell("TOP")
            .unwrap()
            .elements
            .push(Element::Reference {
                cell: "DEVICE".into(),
                origin: Point { x: 10, y: 20 },
                transform: Transform::default(),
                array: None,
            });
        let device = layout.add_cell("DEVICE").unwrap();
        device.elements.push(Element::Text {
            layer,
            origin: Point::default(),
            text: "label".into(),
            style: None,
            text_reference: None,
        });
        device.elements.push(Element::Repeated {
            element: Box::new(Element::Polygon {
                layer,
                points: vec![Point::default(), Point { x: 1, y: 0 }, Point { x: 0, y: 1 }],
            }),
            array: Repetition::Offsets(vec![Point { x: 10, y: 0 }]),
        });
        let collect = |vertices, records| {
            layout.placed_shapes_with_sources("TOP", layer, 3, vertices, records)
        };
        assert!(
            collect(5, 3)
                .unwrap_err()
                .to_string()
                .contains("vertex limit")
        );
        assert!(
            collect(6, 2)
                .unwrap_err()
                .to_string()
                .contains("record visit limit")
        );
        let placed = collect(6, 3).unwrap();
        assert_eq!(placed.len(), 2);
        assert!(placed.iter().all(|s| (s.cell, s.element) == (1, 1)));
        let shapes: Vec<_> = placed.into_iter().map(|s| s.shape).collect();
        assert_eq!(
            shapes,
            layout.placed_shapes("TOP", None, Some(layer), 3).unwrap()
        );
    }
}
