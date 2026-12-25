// macOS only. The reported address is for display, never for connecting.
fn main() {
    let id = std::env::args().nth(1).unwrap_or_default();
    if id.len() != 32 || !id.bytes().all(|b| b.is_ascii_hexdigit()) {
        return;
    }
    let mut uuid = [0u8; 16];
    for (i, octet) in uuid.iter_mut().enumerate() {
        *octet = u8::from_str_radix(&id[i * 2..i * 2 + 2], 16).unwrap();
    }
    if let Ok(Some(bytes)) = corebluetooth_address::peripheral_address(uuid) {
        println!("{}", bytes.map(|n| format!("{n:02X}")).join(":"));
    }
}
