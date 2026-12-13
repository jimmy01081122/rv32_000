"""Generate isolated negative controls and an all-load reference under build/."""
from pathlib import Path
import hashlib
import subprocess
import sys

out = Path("build/soc/mmio-study")
rtl = Path("sim/scripts/rv32_ooo_core.f").read_text().splitlines()
node = Path("verification/soc/text_pair/text_node.sv")


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected a single occurrence of {before!r}")
    return source.replace(before, after)


def model(mode):
    dst = out / mode
    dst.mkdir(parents=True, exist_ok=True)
    files = rtl.copy()
    # The controls were defined on the pre-fix LSU. Keep them separate
    # from the current RTL and require the original source bytes.
    if mode in ("base", "hold", "head"):
        name = "rtl/lsu/rv32_ooo_lsu.sv"
        revision = "070ef2fa9496070c0f43443484a0bcb0e75c0fdf"
        source = subprocess.check_output(["git", "show", f"{revision}:{name}"])
        if hashlib.sha256(source).hexdigest() != "69a37d3ea575f43b206f2f6df559de2a5926796da1819e72d590fc7e294d8ab5":
            raise ValueError("Historical LSU source changed")
        saved = dst / Path(name).name
        saved.write_bytes(source)
        files[files.index(name)] = str(saved)


    def patch(module, changes):
        src, = [f for f in files if f.endswith("/" + module + ".sv")]
        text = Path(src).read_text()
        for key, value in changes:
            text = replace(text, key, value)
        target = dst / Path(src).name
        target.write_text(text)
        files[files.index(src)] = str(target)

    if mode == "hold":
        # Deliberately unsafe for progress. Hold the load in EX0, prevent SQ
        # forwarding and issue to memory only once its full tag is at the head.
        patch("rv32_ooo_lsu", [
            ("wire effective_fwd_valid = fwd_valid",
             "wire fifo_read = agu_addr == 32'h40000000;\n"
             "  wire effective_fwd_valid = !fifo_read && fwd_valid"),
            ("wire external_load_eligible = agu_valid",
             "wire external_load_eligible =\n"
             "      (!fifo_read || (head_load_open && agu_req.uop.rob_tag == sq_retire_rob_tag)) && agu_valid")])
    elif mode == "head":
        # Simple reference. Effective addresses are unavailable in the IQ.
        patch("rv32_ooo_int_iq", [
            ("input  core_state_e core_state,", "input  core_state_e core_state,\n"
             "  input logic head_load_open, input rob_tag_t head_tag,"),
            ("!older_store_in_iq &&", "!older_store_in_iq &&\n"
             "                      (!entries[i].uop.mem.is_load ||\n"
             "                       (head_load_open && entries[i].uop.rob_tag == head_tag)) &&")])
        patch("rv32_ooo_core", [
            ("rv32_ooo_int_iq u_int_iq (", "rv32_ooo_int_iq u_int_iq (\n"
             "    .head_load_open, .head_tag(sq_retire_rob_tag),")])
    elif mode not in ("base", "current"):
        raise ValueError(mode)

    # Export observations from the existing unmodified CPU/bridge fixture.
    src = replace(node.read_text(), "output logic trap,", """output logic trap,
  output logic retired, blocked, forwarding,
  output logic [31:0] retire_pc, retire_insn, retire_result,""")
    src = replace(src, "endmodule", """  assign retired = trace_out.retire_valid;
  assign retire_pc = trace_out.pc;
  assign retire_insn = trace_out.insn;
  assign retire_result = trace_out.int_dst_data;
  assign blocked = cpu.agu_valid && cpu.agu_req.uop.mem.is_load &&
                   cpu.agu_addr == 32'h40000000 && !cpu.lsu_ready &&
                   cpu.int_issue_valid && !cpu.int_issue_ready &&
                   cpu.int_issue_uop.rob_tag == cpu.sq_retire_rob_tag;
  assign forwarding = cpu.agu_valid && cpu.agu_addr == 32'h40000000 &&
                      cpu.u_lsu.effective_fwd_valid && cpu.lsu_ready;
endmodule""")
    (dst / node.name).write_text(src)
    (dst / "files.f").write_text("\n".join(files + ["rtl/soc/rv32_axil_bridge.sv", str(dst / node.name)]) + "\n")


if __name__ == "__main__":
    model(sys.argv[1])
