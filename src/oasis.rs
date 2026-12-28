//! OASIS 1.0 interchange for the representable layout subset.
mod binary;
mod reader;
mod trapezoid;
mod writer;
pub(crate) use writer::write_compressed;

pub(crate) use binary::legal_string;
#[cfg(test)]
use reader::read;
pub(crate) use reader::read_filtered_cells;
pub(crate) use writer::{Preflight, check_element, check_property, write};

const MAGIC: &[u8; 13] = b"%SEMI-OASIS\r\n";
const MAX_BLOCK: usize = 64 * 1024 * 1024;
pub(crate) const MAX_STRING: usize = 1024 * 1024;
pub(crate) const MAX_POINTS: usize = 4 * 1024 * 1024;
const ORIGIN: crate::Point = crate::Point { x: 0, y: 0 };

// OASIS stores DBU per micrometre, GDS and Layout store metres per DBU.
// Dividing the rounded binary value 1e-6 twice can turn 1000 into
// 1000.0000000000001, which changes the grid in independent readers.
// Use a whole-picometre grid only if its encoding matches the input exactly.
fn metres_per_dbu(unit: f64) -> f64 {
    let pm = (1_000_000.0 / unit).round() as u32;
    if pm != 0 && unit == 1_000_000.0 / f64::from(pm) {
        f64::from(pm) / 1e12
    } else {
        1e-6 / unit
    }
}

pub(crate) fn dbu_per_micron(metres: f64) -> f64 {
    let pm = (metres * 1e12).round() as u32;
    if pm != 0 && metres == f64::from(pm) / 1e12 {
        1_000_000.0 / f64::from(pm)
    } else {
        1e-6 / metres
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Element, Error, Interval, Layer, PathEnds, Point, PropertyValue, Repetition};
    use std::collections::BTreeSet;

    #[test]
    fn exact_picometre_grids_round_trip_without_snapping_nearby_values() {
        for pm in [1, 125, 300, 500, 1000, 2000, 5000, 1_000_000, u32::MAX] {
            let metres = f64::from(pm) / 1e12;
            let unit = 1_000_000.0 / f64::from(pm);
            assert_eq!(metres_per_dbu(unit), metres);
            assert_eq!(dbu_per_micron(metres), unit);
            for other in [unit.next_down(), unit.next_up()] {
                assert_eq!(metres_per_dbu(other), 1e-6 / other);
            }
            for other in [metres.next_down(), metres.next_up()] {
                assert_eq!(dbu_per_micron(other), 1e-6 / other);
            }
        }
    }

    // Independently assembled non-strict stream, table offsets stored in START.
    fn fixture(records: &[u8], signature: u8) -> Vec<u8> {
        let mut bytes = MAGIC.to_vec();
        bytes.extend([1, 3, b'1', b'.', b'0', 0, 0xe8, 7]); // 1000 DBU per micrometer
        bytes.extend([0; 13]);
        bytes.extend(records);
        let pad = if signature == 0 { 252 } else { 248 };
        bytes.extend([2, (pad as u8 & 127) | 128, 1]);
        bytes.resize(bytes.len() + pad, 0);
        bytes.push(signature);
        if signature != 0 {
            let sum = if signature == 1 {
                let mut crc = flate2::Crc::new();
                crc.update(&bytes);
                crc.sum()
            } else {
                bytes.iter().fold(0u32, |n, v| n.wrapping_add((*v).into()))
            };
            bytes.extend(sum.to_le_bytes());
        }
        bytes
    }
    #[test]
    fn filter_keeps_relative_and_dimension_modals() {
        let r = [
            13, 1, // cell name defined later
            20, 0x7b, 2, 0, 3, 5, 20, 40, // rect layer 2 at (10,20)
            16, // XYRELATIVE
            20, 0x19, 4, 5, 8, // layer 4, inherited datatype and size, delta (-2,4)
            4, 1, b'A', 1,
        ];
        let selected = BTreeSet::from([Layer {
            number: 4,
            datatype: 0,
        }]);
        let layout = read(
            fixture(&r, 0).as_slice(),
            Some(&selected),
            512 * 1024 * 1024,
        )
        .unwrap();
        assert_eq!(layout.cells[0].name, "A");
        assert_eq!(layout.cells[0].elements.len(), 1);
        let Element::Polygon { points, .. } = &layout.cells[0].elements[0] else {
            panic!()
        };
        assert_eq!(points[0], Point { x: 8, y: 24 });
        assert_eq!(points[2], Point { x: 11, y: 29 });
    }
    #[test]
    fn shape_and_text_reuse_regular_array_without_expansion() {
        let records = [
            14, 1, b'A', 20, 0x7f, 2, 0, 3, 5, 20, 40, 1, 2, 1, 11, 12, 19, 0x7f, 1, 4, 5, 0, 0, 0,
            6, 1, b'T', 1,
        ];
        let original = read(fixture(&records, 0).as_slice(), None, 512 * 1024 * 1024).unwrap();
        assert_eq!(original.cells[0].elements.len(), 2);
        for elem in &original.cells[0].elements {
            let Element::Repeated { array, .. } = elem else {
                panic!("array expanded")
            };
            assert!(matches!(array,Repetition::Regular(a) if (a.columns,a.rows)==(4,3)));
        }
        let Element::Repeated { element, .. } = &original.cells[0].elements[1] else {
            unreachable!()
        };
        assert!(matches!(element.as_ref(), Element::Text {text,..} if text=="T"));
        let mut encoded = Vec::new();
        write(&original, &mut encoded).unwrap();
        let decoded = read(encoded.as_slice(), None, 512 * 1024 * 1024).unwrap();
        assert_eq!(original.cells, decoded.cells);
    }

    #[test]
    fn circle_radius_and_center_survive_filtering_and_compact_repetition() {
        let stream = fixture(
            &[
                14, 1, b'A', 27, 0x3b, 1, 2, 9, 4, 16, // radius 9 at (2,8)
                16, 27, 0x1d, 3, 3, 10, 2, 2,
                11, // reuse radius, delta (-1,5), 4 copies along +x
            ],
            0,
        );
        let layers = BTreeSet::from([Layer {
            number: 3,
            datatype: 2,
        }]);
        let d = read(stream.as_slice(), Some(&layers), 2048).unwrap();
        let Element::Repeated { element, array } = &d.cells[0].elements[0] else {
            panic!()
        };
        assert!(matches!(array,Repetition::Regular(a) if a.columns==4));
        assert!(matches!(
            element.as_ref(),
            Element::Circle {
                center: Point { x: 1, y: 13 },
                radius: 9,
                ..
            }
        ));
        let mut serialized = vec![];
        write(&d, &mut serialized).unwrap();
        assert_eq!(
            read(serialized.as_slice(), None, 2048).unwrap().cells,
            d.cells
        );
    }

    #[test]
    fn compact_trapezoid_updates_dimensions_for_other_layers() {
        // Type 20 is an isosceles triangle whose width is twice its height.
        // The following rectangle reuses both dimensions on a different layer.
        let stream = fixture(&[14, 1, b'A', 26, 0xa3, 1, 0, 20, 5, 20, 1, 2], 0);
        let layers = BTreeSet::from([Layer {
            number: 2,
            datatype: 0,
        }]);
        let d = read(stream.as_slice(), Some(&layers), 2048).unwrap();
        assert_eq!(d.cells[0].elements.len(), 1);
        let Element::Polygon { points, .. } = &d.cells[0].elements[0] else {
            panic!()
        };
        assert_eq!(points[2], Point { x: 10, y: 5 });
        for rec in [
            &[26, 0xe3, 1, 0, 20, 10, 5][..],
            &[26, 0x83, 1, 0, 26],
            &[27, 3, 1, 0],
        ] {
            let mut bytes = vec![14, 1, b'A'];
            bytes.extend(rec);
            assert!(matches!(
                read(fixture(&bytes, 0).as_slice(), None, 2048),
                Err(Error::Invalid(_))
            ));
        }
    }
    #[test]
    fn retained_budget_covers_filtered_modals_and_resolved_names() {
        let filtered = BTreeSet::new();
        let mut rec = vec![14, 1, b'A', 21, 0x3b, 1, 0, 4, 100];
        rec.extend([0; 100]);
        rec.extend([0, 0]);
        assert!(matches!(
            read(fixture(&rec, 0).as_slice(), Some(&filtered), 512),
            Err(Error::Unsupported(_))
        ));
        // Forward TEXTSTRING shared by 20 labels expands into 20 owned Strings.
        let mut labels = vec![14, 1, b'A'];
        for _ in 0..20 {
            labels.extend([19, 0x7b, 0, 1, 0, 0, 0]);
        }
        labels.extend([6, 100]);
        labels.extend([b'T'; 100]);
        labels.push(0);
        let f = fixture(&labels, 0);
        assert!(matches!(
            read(f.as_slice(), None, 5500),
            Err(Error::Unsupported(_))
        ));
        assert!(read(f.as_slice(), None, 9000).is_ok());
    }

    #[test]
    fn property_values_tables_and_owners_survive_roundtrip() {
        let mut records = vec![
            28, 0x16, 0, 15, 1, // file property: name and N-string both forward referenced
            3, 1, b'A', 28, 0x14, 1, b'N', 11, 2, 0, 0xff, // CELLNAME owns binary metadata
            11, 2, b'L', b'1', 4, 1, 4, 2, 3, 28, 0x04, 1,
            b'L', // named layer with empty value list
            13, 0, 28, 0x14, 1, b'C', 9, 5, // cell's signed value = -2
            20, 0x63, 1, 3, 5, 6, 28, 0x77, 0, 8, // shape property uses all value categories
        ];
        records.extend([0xff; 9]);
        records.push(1); // unsigned u64::MAX
        records.push(9);
        records.extend([0x81, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 2]); // i64::MIN
        records.extend([4, 1, 3, 0, 5, 10, 1, b'A', 14, 0, 12, 1, b'B', 29]); // exact 1/3, real 5, ascii, binary ref, name; reuse entire prop
        records.extend([7, 1, b'P', 9, 2, 0, 0xff, 9, 1, b'X']);
        let layout = read(fixture(&records, 0).as_slice(), None, 1 << 20).unwrap();
        assert_eq!(
            layout.properties[0].values,
            [PropertyValue::Name("X".into())]
        );
        assert_eq!(layout.layer_names[0].layers, Interval::Range(1, 4));
        assert_eq!(layout.layer_names[0].properties[0].name, "L");
        let c = &layout.cells[0];
        assert_eq!(c.properties[0].values, [PropertyValue::Signed(-2)]);
        assert_eq!(
            c.name_properties[0].values,
            [PropertyValue::Binary(vec![0, 255])]
        );
        let p = c.elements[0].properties();
        assert_eq!(p.len(), 2);
        assert_eq!(p[0], p[1]);
        assert!(p[0].standard);
        assert_eq!(
            p[0].values,
            vec![
                PropertyValue::Unsigned(u64::MAX),
                PropertyValue::Signed(i64::MIN),
                PropertyValue::Ratio {
                    negative: false,
                    numerator: 1,
                    denominator: 3
                },
                PropertyValue::Real(5.0),
                PropertyValue::Ascii("A".into()),
                PropertyValue::Binary(vec![0, 255]),
                PropertyValue::Name("B".into())
            ]
        );
        let mut out = vec![];
        write(&layout, &mut out).unwrap();
        assert_eq!(read(out.as_slice(), None, 1 << 20).unwrap(), layout);
    }

    #[test]
    fn irregular_repetitions_use_cumulative_offsets_and_reuse() {
        for (bytes, points) in [
            (vec![4, 1, 3, 5], vec![(3, 0), (8, 0)]),
            (vec![5, 1, 2, 3, 5], vec![(6, 0), (16, 0)]),
            (vec![6, 1, 3, 5], vec![(0, 3), (0, 8)]),
            (vec![7, 1, 2, 3, 5], vec![(0, 6), (0, 16)]),
            (vec![10, 1, 15, 4, 16], vec![(-3, 2), (-2, 2)]),
            (vec![11, 1, 2, 15, 4, 16], vec![(-6, 4), (-4, 4)]),
        ] {
            let mut records = vec![14, 1, b'A', 20, 0x67, 1, 0, 3, 4];
            records.extend(bytes);
            records.extend([20, 4, 0]); // next shape reuses the offsets
            let layout = read(fixture(&records, 0).as_slice(), None, 8192).unwrap();
            for e in &layout.cells[0].elements {
                let Element::Repeated {
                    array: Repetition::Offsets(v),
                    ..
                } = e
                else {
                    panic!()
                };
                assert_eq!(
                    v,
                    &points
                        .iter()
                        .map(|&(x, y)| Point { x, y })
                        .collect::<Vec<_>>()
                );
            }
            let mut out = vec![];
            write(&layout, &mut out).unwrap();
            assert_eq!(read(out.as_slice(), None, 8192).unwrap(), layout);
        }
    }

    #[test]
    fn extended_path_preserves_end_lengths() {
        let r = [14, 1, b'A', 22, 0xfb, 1, 2, 3, 15, 5, 8, 4, 1, 0x20, 0, 0];
        let layout = read(fixture(&r, 0).as_slice(), None, 2048).unwrap();
        assert!(matches!(
            layout.cells[0].elements[0],
            Element::ExtendedPath {
                ends: PathEnds::Explicit { begin: -2, end: 4 },
                width: 6,
                ..
            }
        ));
        let mut out = vec![];
        write(&layout, &mut out).unwrap();
        assert_eq!(read(out.as_slice(), None, 2048).unwrap(), layout);
    }

    #[test]
    fn annotated_tables_bind_matching_text_names_and_raw_values() {
        let records = [
            6, 1, b'X', 7, 28, 0x16, 5, 14,
            9, // TEXTSTRING 7 owns property name 5, binary value 9
            8, 1, b'P', 5, 28, 0x16, 5, 8, 42, // PROPNAME 5 has a self-named property
            10, 2, 0, 0xff, 9, 28, 0x06, 5, // binary PROPSTRING 9 has an empty property
            14, 1, b'A', 19, 0x7b, 7, 1, 0, 0, 0, // label reads TEXTSTRING 7
            28, 0x16, 5, 14, 9,
        ];
        let d = read(fixture(&records, 0).as_slice(), None, 1 << 20).unwrap();
        assert_eq!(d.table_properties.len(), 3);
        assert_eq!(
            d.table_properties[0].properties[0].values,
            [PropertyValue::ReferencedString {
                reference: 9,
                value: Box::new(PropertyValue::Binary(vec![0, 255]))
            }]
        );
        let mut out = vec![];
        write(&d, &mut out).unwrap();
        let round = read(out.as_slice(), None, 1 << 20).unwrap();
        assert_eq!(round, d);
        assert!(
            matches!(round.cells[0].elements[0].unadorned(),Element::Text{text,..} if text=="X")
        );
        let mut ambiguous = records.to_vec();
        ambiguous.extend([6, 1, b'X', 8]);
        let d = read(fixture(&ambiguous, 0).as_slice(), None, 1 << 20).unwrap();
        assert!(
            d.table_properties
                .iter()
                .any(|t| t.reference == Some(8) && t.properties.is_empty())
        );
        assert!(matches!(
            d.cells[0].elements[0].unadorned(),
            Element::Text {
                text_reference: Some(7),
                ..
            }
        ));
    }
    #[test]
    fn equal_values_keep_distinct_bindings_on_every_owner() {
        use crate::{PropertyValue as V, TableEntry};
        let mut records = vec![];
        for (id, note) in [(7, 1), (3, 2), (5, 0)] {
            records.extend([6, 1, b'X', id]);
            if note != 0 {
                records.extend([28, 0x14, 1, b'Q', 8, note]);
            }
        }
        records.extend([8, 1, b'P', 11, 28, 4, 1, b'Q']); // decorated PROPNAME 11
        for (id, note) in [(9, 3), (12, 4)] {
            records.extend([10, 1, b'v', id, 28, 0x14, 1, b'Q', 8, note]);
        }
        records.extend([4, 6, b'O', b'R', b'P', b'H', b'A', b'N', 4, 28, 4, 1, b'Q']); // CELLNAME without a CELL
        records.extend([14, 1, b'A']);
        for (id, layer) in [(7, 1), (3, 2), (5, 1)] {
            records.extend([19, 0x7b, id, layer, 0, 0, 0]);
        }
        records.extend([19, 0x5b, 1, b'X', 1, 0, 0, 0]); // same literal TEXT
        records.extend([28, 0x36, 11, 13, 9, 14, 12, 12, 1, b'v']); // two refs and one literal
        records.extend([28, 4, 1, b'P']); // same literal PROPNAME
        let d = read(fixture(&records, 0).as_slice(), None, 1 << 20).unwrap();
        let elems = &d.cells[0].elements;
        let ids: Vec<_> = elems
            .iter()
            .map(|e| match e.unadorned() {
                Element::Text { text_reference, .. } => *text_reference,
                _ => panic!(),
            })
            .collect();
        assert_eq!(ids, [Some(7), Some(3), Some(5), None]);
        let props = elems[3].properties();
        assert_eq!(props[0].name_reference, Some(11));
        assert_eq!(props[1].name_reference, None);
        assert_eq!(
            props[0].values,
            [
                V::ReferencedString {
                    reference: 9,
                    value: Box::new(V::Ascii("v".into()))
                },
                V::ReferencedString {
                    reference: 12,
                    value: Box::new(V::Binary(vec![b'v']))
                },
                V::Name("v".into())
            ]
        );
        assert!(d.table_properties.iter().any(|t| t.entry
            == TableEntry::CellName("ORPHAN".into())
            && t.properties[0].name == "Q"));
        let mut out = vec![];
        write(&d, &mut out).unwrap();
        assert_eq!(read(out.as_slice(), None, 1 << 20).unwrap(), d);
        let layers = BTreeSet::from([Layer {
            number: 1,
            datatype: 0,
        }]);
        let filtered = read(out.as_slice(), Some(&layers), 1 << 20)
            .unwrap()
            .subtree("A")
            .unwrap();
        let mut out = vec![];
        write(&filtered, &mut out).unwrap();
        assert_eq!(read(out.as_slice(), None, 1 << 20).unwrap(), filtered);
        let mut modified = d.clone();
        modified.cells[0].elements.swap(0, 1);
        modified.cells[0].elements[3].set_properties(props.iter().cloned().rev().collect());
        let mut out = vec![];
        write(&modified, &mut out).unwrap();
        assert_eq!(read(out.as_slice(), None, 1 << 20).unwrap(), modified);
        if let Element::Text { text, .. } = &mut modified.cells[0].elements[0] {
            *text = "Y".into();
        }
        assert!(
            write(&modified, &mut vec![])
                .unwrap_err()
                .to_string()
                .contains("different bytes")
        );
    }
    #[test]
    fn editing_an_explicit_definition_cannot_capture_an_automatic_slot() {
        let records = [
            6, 1, b'X', 0, 28, 4, 1, b'Q', 14, 1, b'A', 19, 0x7b, 0, 1, 0, 0, 0,
        ];
        let mut model = read(fixture(&records, 0).as_slice(), None, 4096).unwrap();
        assert_eq!(model.table_properties[0].reference, Some(0));
        model.table_properties[0].reference = None;
        assert!(
            write(&model, &mut vec![])
                .unwrap_err()
                .to_string()
                .contains("without an explicit definition")
        );
    }
    #[test]
    fn oversized_real_integer_keeps_exact_property_semantics() {
        // 2^53+1 stored with real type 0, then the same value is reused by PROPERTY 29.
        let r = [
            28, 0x14, 1, b'P', 0, 0x81, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x10, 29,
        ];
        let l = read(fixture(&r, 0).as_slice(), None, 4096).unwrap();
        assert_eq!(
            l.properties[0].values,
            [PropertyValue::Ratio {
                negative: false,
                numerator: (1 << 53) + 1,
                denominator: 1
            }]
        );
        assert_eq!(l.properties[0], l.properties[1]);
    }
    fn stored_block(bytes: &[u8]) -> Vec<u8> {
        // Final raw DEFLATE stored block. Identical on every implementation.
        let len = u16::try_from(bytes.len()).unwrap();
        let mut block = vec![34, 0, len as u8, len as u8 + 5, 1];
        block.extend(len.to_le_bytes());
        block.extend((!len).to_le_bytes());
        block.extend(bytes);
        block
    }
    #[test]
    fn strict_name_table_can_begin_at_a_forward_referenced_compressed_block() {
        let mut records = vec![13, 4];
        records.extend(stored_block(&[4, 1, b'A', 4]));
        let mut stream = fixture(&records, 0);
        stream[22..24].copy_from_slice(&[1, 36]); // CELLNAME table starts at the CBLOCK
        assert_eq!(
            read(stream.as_slice(), None, 4096).unwrap().cells[0].name,
            "A"
        );
        stream[23] = 37;
        assert!(
            read(stream.as_slice(), None, 4096)
                .unwrap_err()
                .to_string()
                .contains("offset 37")
        );
        let mut payload = vec![0];
        payload.extend([4, 1, b'A', 4]);
        let mut nested = vec![13, 4];
        nested.extend(stored_block(&payload));
        let mut bad = fixture(&nested, 0);
        bad[22..24].copy_from_slice(&[1, 36]);
        assert!(read(bad.as_slice(), None, 4096).is_err());
    }
    #[test]
    fn strict_and_loose_table_layouts_and_literal_rules() {
        let records = [4, 1, b'A', 1, 13, 1, 4, 1, b'B', 2, 13, 2];
        let mut loose = fixture(&records, 0);
        loose[23] = 40; // non-strict directory may point beyond a stray entry
        assert_eq!(read(loose.as_slice(), None, 4096).unwrap().cells.len(), 2);
        loose[22..24].copy_from_slice(&[1, 34]);
        assert!(
            read(loose.as_slice(), None, 4096)
                .unwrap_err()
                .to_string()
                .contains("discontiguous")
        );
        let mut literal = fixture(&[4, 1, b'A', 1, 14, 1, b'A'], 0);
        literal[22..24].copy_from_slice(&[1, 34]);
        assert!(
            read(literal.as_slice(), None, 4096)
                .unwrap_err()
                .to_string()
                .contains("literal")
        );
        let mut same = fixture(&[4, 1, b'A', 1, 4, 1, b'A', 1, 13, 1], 0);
        same[22..24].copy_from_slice(&[1, 34]);
        assert!(read(same.as_slice(), None, 4096).is_ok());
        for bytes in [
            &[4, 1, b'A', 1, 4, 1, b'B', 1][..],
            &[4, 1, b'A', 1, 4, 1, b'A', 2],
            &[3, 1, b'A', 4, 1, b'B', 1],
        ] {
            assert!(matches!(
                read(fixture(bytes, 0).as_slice(), None, 4096),
                Err(Error::Invalid(_))
            ));
        }
    }
    #[test]
    fn errors_identify_compressed_records_and_forward_property_bindings() {
        for (payload, local) in [
            (vec![14, 1, b'A', 20, 0x67, 1, 0, 1, 2, 12], 3),
            (vec![14, 1, b'A', 28, 0x14, 1, b'P', 15, 7], 3),
        ] {
            let f = fixture(&stored_block(&payload), 0);
            let message = read(f.as_slice(), None, 4096).unwrap_err().to_string();
            assert!(
                message.contains("file offset 34")
                    && message.contains(&format!("CBLOCK offset {local}")),
                "{message}"
            );
        }
    }
    #[test]
    fn checks_signatures_and_end_boundary() {
        for scheme in [1, 2] {
            let mut file = fixture(&[14, 1, b'A'], scheme);
            assert!(read(file.as_slice(), None, 512 * 1024 * 1024).is_ok());
            *file.last_mut().unwrap() ^= 1;
            assert!(matches!(
                read(file.as_slice(), None, 512 * 1024 * 1024),
                Err(Error::Invalid(_))
            ));
        }
        let mut file = fixture(&[], 0);
        file.push(0);
        assert!(matches!(
            read(file.as_slice(), None, 512 * 1024 * 1024),
            Err(Error::Invalid(_))
        ));
    }
    #[test]
    fn refuses_unknown_records_and_oversized_blocks() {
        for rec in [&[35u8][..], &[34, 0, 0xff, 0xff, 0xff, 0xff, 1]] {
            assert!(matches!(
                read(fixture(rec, 0).as_slice(), None, 512 * 1024 * 1024),
                Err(Error::Unsupported(_))
            ));
        }
        assert!(matches!(
            read(fixture(&[13, 0], 0).as_slice(), None, 512 * 1024 * 1024),
            Err(Error::Invalid(_))
        ));
    }
}
