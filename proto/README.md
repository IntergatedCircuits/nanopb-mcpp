# Shipped options

`google/protobuf/*.options` give the well-known types that hold strings,
bytes or repeated fields the bounds nanopb needs:

| Type | Field | Bound |
| ---- | ----- | ----- |
| `Any` | `type_url` | 96 characters |
| `Any` | `value` | 128 octets |
| `FieldMask` | `paths` | 8 paths of 32 characters |
| `StringValue` | `value` | 64 characters |
| `BytesValue` | `value` | 64 octets |

`Empty`, `Timestamp`, `Duration` and the numeric wrappers need no bounds.
`nanopb_mcpp_generate()` adds this directory to the end of nanopb's
options path, so an options file with the same path in one of your import or
options directories takes its place.
