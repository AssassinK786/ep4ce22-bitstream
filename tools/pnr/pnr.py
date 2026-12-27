#!/usr/bin/env python3
"""Open place-and-route prototype for the EP4CE22 (DE0-Nano), no Quartus involved.

Flow:  Verilog --yosys (generic synth, abc -lut 4)--> JSON netlist
       --> pack (LUT + DFF into LEs) --> place (annealing over a few LABs)
       --> route (intra-LAB + vertical neighbour links, only hops with decoded codes)
       --> design directory in the format tools/blinky_gen.py reads (extra.qsf placement,
           LUT masks as a .vo, routing hops as pips.json), so the decoded bit models emit the RBF.

Reach of this prototype (what is decoded today):
  * logic in a vertical stack of LABs whose clock tree is measured (default (38,30..32))
  * one global clock from PIN_R8, every FF clocked directly from BLK_CLK_BUF_I5
  * one output: the FF of LE N2 in LAB (38,31) -> LED0 (PIN_A15) (fuzz/paths.json)
  * inputs of a LUT come from: its own FF (datac), an LE local line, an LE buffer of the same LAB
    through a local interconnect line, or a vertical neighbour's buffer (fuzz/li_struct.json);
    a hop is used only if both its line code (li_struct) and its LUT-input code (lim_codes_ll) exist.
usage: python3 tools/pnr/pnr.py design.v NAME [--labs 38,30:38,31:38,32] [--seed N]
"""
import os, re, sys, json, math, zlib, random, shutil, subprocess, collections, itertools, tempfile, time

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools")
from rbf import Rbf

LIM = json.load(open(R + "/fuzz/lim_codes_ll.json"))
LIS = json.load(open(R + "/fuzz/li_struct.json"))
PORTS = ["dataa", "datab", "datac", "datad"]
# decoded inter-LAB routes (tools/wire_harvest.py): every hop has a code in fuzz/wire_hops.json.
# CHAINS[(sx, sy, buffer)] -> [route]; route = [[type, x, y, i], ...] from LE_BUFFER to LOCAL_INTERCONNECT
CHAINS = collections.defaultdict(list)
_wc = os.path.join(R, "fuzz", "wire_chains.json")
for _r in (json.load(open(_wc)) if os.path.exists(_wc) and not os.environ.get("PNR_PROVEN_ONLY") else []):
    if _r[0][0] == "LE_BUFFER" and _r[-1][0] == "LOCAL_INTERCONNECT":
        CHAINS[(_r[0][1], _r[0][2], _r[0][3])].append(_r)
import glob as _glob                       # vertical column chains (tools/col_vert.py), expanded per row phase
_LEGAL = {tuple(map(int, l.split())) for l in open(os.path.join(R, "work", "grid", "legal.txt"))}
# PNR_HORIZ=1 (default off): also horizontal hops (tools/row_horiz.py -> fuzz/row_horiz_<dest x>.json, validated
# entries only); PNR_HORIZ_ONLY="xs,xd,buf,..,line;..." restricts them (bisection). With PNR_HORIZ the li_struct
# direct-link codes for horizontal sources (@+-1,0) are not offered: only the measured table is.
HORIZ = bool(os.environ.get("PNR_HORIZ"))
_files = [(_f, "v") for _f in _glob.glob(os.path.join(R, "fuzz", "col_vert_*.json"))]
if HORIZ:
    _files += [(_f, "h") for _f in _glob.glob(os.path.join(R, "fuzz", "row_horiz_*.json"))]
PROVEN = bool(os.environ.get("PNR_PROVEN_ONLY"))   # only board-PASS table entries (at their proven phase); vertical
# direct links (I1 up / I30 down) only in column 38, where they are board-proven
for _f, _kind in _files:
    for _e in json.load(open(_f)):
        if os.environ.get("PNR_VALIDATED_ONLY") and _e.get("validated") is False:
            continue                       # single-row (unvalidated) chain codes excluded on request
        if PROVEN and not str(_e.get("board", "")).startswith("PASS"):
            continue                       # PNR_PROVEN_ONLY: board-proven entries only
        if _kind == "h" and (_e.get("validated") is False or (os.environ.get("PNR_HORIZ_ONLY") and
                [_e["xs"], _e["x"]] + [h[3] for h in _e["chain"]] not in
                [[int(v) for v in c.split(",")] for c in os.environ["PNR_HORIZ_ONLY"].split(";")])):
            continue
        if _kind == "v" and os.environ.get("PNR_COLV_ONLY") and [h[3] for h in _e["chain"]] not in \
                [[int(v) for v in c.split(",")] for c in os.environ["PNR_COLV_ONLY"].split(";")]:
            continue                       # bisection: only this chain (buffer,C4..,line indices)
        for _yd in range(1, 34):
            _ph = _e.get("board_phase", _e["phase"]) if PROVEN else _e["phase"]
            if (_ph is not None and _yd % 4 != _ph) or _e.get("row", _yd) != _yd or (_e["x"], _yd) not in _LEGAL or (PROVEN and not 25 <= _yd <= 33):
                continue
            if os.environ.get("PNR_CORE") and _kind == "v" and not _e.get("core") and \
                    (len(_e["bits"]) > 5 or any(abs(b_[1]) > 300 for b_ in _e["bits"])):
                continue                       # long code without a clean core: holds bits of the measuring design
            # 6t: PNR_ROWS_ONLY: only dest rows where the code was measured or passed on the board (a code from few rows can hold
            # row-specific bits: 38:99 at row 29 gives bits outside the frame)
            if os.environ.get("PNR_ROWS_ONLY") and _yd not in _e.get("rows_pass", _e.get("rows", [_yd])) and _e.get("row") != _yd and \
                    not (os.environ.get("PNR_CORE") and _e.get("core")) and \
                    not ("rows_pass" not in _e and "row" not in _e and len(_e["bits"]) <= 5 and all(abs(b_[1]) <= 300 for b_ in _e["bits"])):
                continue                       # short codes close to the LAB do repeat every 4 rows
            _r = [[h[0], _e["x"] + h[1], _yd + h[2], h[3]] for h in _e["chain"]]
            if (_r[0][1], _r[0][2]) in _LEGAL:
                CHAINS[(_r[0][1], _r[0][2], _r[0][3])].append(_r)
REACH = collections.defaultdict(set)       # (src LAB, dst LAB) -> buffers with a decoded route
for (_x, _y, _b), _rs in CHAINS.items():
    for _r in _rs:
        REACH[((_x, _y), (_r[-1][1], _r[-1][2]))].add(_b)
# FT mode: hops = REACH + the column-38 direct vertical links (buffer I1 of LE N0 up, I30 of LE N30 down; li_struct,
# routed by the router's "buf" option), so a feed-through leg may also use them
EREACH = collections.defaultdict(set)
for _k, _v in REACH.items():
    EREACH[_k] |= _v
for _y in range(1, 34):
    if (38, _y) in _LEGAL and (38, _y + 1) in _LEGAL:
        EREACH[((38, _y), (38, _y + 1))].add(1)
        EREACH[((38, _y + 1), (38, _y))].add(30)
# PNR_CLKLINE="37,32:3;..": LAB clock line per LAB (default I5) = the line Quartus used in the TREE measurement
CLKLINE = {tuple(map(int, a.split(","))): int(b) for a, b in (t.split(":") for t in os.environ.get("PNR_CLKLINE", "").split(";") if t)}
# PNR_FEEDTHRU=K (default 0 = off, old behaviour byte for byte): up to K combinational feed-through LEs. A net
# crossing S -> T with no direct hop from its driver's buffers is routed S -> (LUT buffer in LAB M) -> T, where
# M = S ("fan-out copy": the copy sits on a slot whose buffer has the S -> T hop) or another LAB of the set with
# hops S -> M (from the driver's buffer) and M -> T. The feed-through is an ordinary comb LE (1-input LUT,
# out = in, on datad or datac only), so it is explicit in the netlist, pnr.json and simcheck2.
FT = int(os.environ.get("PNR_FEEDTHRU", "0") or 0)
FTC = int(os.environ.get("PNR_FT_COST", "60"))     # placer penalty per feed-through (keeps their number low)
LED_LAB, LED_LE = (38, 31), 2           # FF N3 of LAB (38,31) drives LED0 (decoded output path)
# measured pin paths (tools/pnr/io_probe.py): pin -> slot LE, its bits, and (inputs) the local line / LUT port
# All pins are measured together (io_probe.py --all), so their routes don't collide: one bundle table,
# applied whenever a design uses any pin besides LED0, with all 13 slots reserved.
BUNDLES = {"all": "io_paths_all.json",          # 6 inputs + LED1..7 in LAB (38,30)
           "out31": "io_paths_out31.json",      # LED1..7 in LAB (38,31) N4..N16, no inputs
           "m9k33": "m9k_rom33.json",           # out31 + M9K_X33_Y31 ROM: MA0..7 (38,32) N16..30, MQ0..6 (38,31) N18..30, MQ7 N0
           "mul42": "mul42.json",               # out31 + 9x9 multiplier X42_Y31: MA0..7 as m9k33, MP0..7 on the MQ slots
           "m9kgpio": "m9kgpio.json",           # m9k33 + the four GPIO pins of gpio32, measured in one specimen
           "gpio32n": "gpio32n.json",           # GPIO pins only (no LED1..7 bundle): (38,31) N4..N16 stay free
           "gpioin2": "gpioin2.json",           # C11 + D11 only (N4/N6/N8 free), 2026-12-07
           "gpioin": "gpioin.json",             # gpio32 + input pin D11 (JP1 38) at (38,32) N10, one specimen (2026-12-04)
           "gpio32": "gpio32.json"}             # out31 + GPIO_0 C11 B11 A12 B12 (JP1 35/36/37/40) at (38,32) N2/N4/N6/N8
IOALL, IO_SLOT, IO = {}, {}, {}
BUNDLE = "all"


def load_bundle(name):
    global BUNDLE
    BUNDLE = name
    f = R + "/fuzz/" + BUNDLES[name]
    IOALL.clear(); IO_SLOT.clear(); IO.clear()
    IOALL.update(json.load(open(f)) if os.path.exists(f) else {"inputs": {}, "outputs": {}, "routes": {}})
    IO_SLOT["A15"] = [LED_LAB[0], LED_LAB[1], LED_LE]        # LED0: decoded path in fuzz/paths.json
    IO_SLOT.update({p: v for p, v in IOALL["inputs"].items()})
    IO_SLOT.update({p: v for p, v in IOALL["outputs"].items()})
    IO.update({p: {"route": IOALL["routes"][p]} for p in IOALL["inputs"]})


load_bundle("all")


def read_pins(path):
    """constraint file: 'port[bit] PIN' or 'port PIN' per line; returns {(port, bit): pin}"""
    pins = {}
    for l in open(path):
        l = l.split("#")[0].split()
        if len(l) == 2:
            m = re.match(r"(\w+)(?:\[(\d+)\])?$", l[0])
            pins[(m[1], int(m[2] or 0))] = l[1].upper()
    return pins


def add_io(ports, luts, dffs, pins, absorb=True):
    """Insert a register LE per input pin (pin -> LUT -> FF at the pin's slot; users read the FF) and per
    output pin (net -> LUT -> FF at the LED's slot). Returns (fixed LE names -> slot, pin nets -> (pin, port))."""
    fixed, ext, outs = {}, {}, []
    absorbed = ADD_IO_ABSORBED
    for (pname, bit), pin in pins.items():
        if pname == "clk":
            continue
        if pin not in IO_SLOT:
            sys.exit(f"pnr: pin {pin} has no decoded path (run tools/pnr/io_probe.py {pin})")
        direction, bits = ports[pname]
        net = bits[bit]
        _inv_tab = json.load(open(R + "/fuzz/io_out_invert.json")) if os.path.exists(R + "/fuzz/io_out_invert.json") else {}
        if direction == "output" and net in INV_OUT:
            print(f"pnr: note: output {pname}[{bit}] (pin {pin}) is driven by a power-up-high register (init 1) -> " + ("I/O-cell output inversion" if pin in _inv_tab else "no measured output-inversion bit for this pin, using an inverting output register (+1 cycle)"))
        if direction == "output" and net in INV_OUT and absorb and pin in _inv_tab:
            own = [f for f in dffs if f["q"] == INV_OUT[net] and f["name"] not in fixed and f["name"] not in USER_PLACED]
            if own:                                 # stored (inverted) register at the slot, pin inverts it back
                fixed[own[0]["name"]] = tuple(IO_SLOT[pin])
                absorbed[pin] = own[0]["name"]
                INVERTED_PINS.add(pin)
                outs.append(pin)
                continue
        if direction == "output" and net in INV_OUT:  # power-up-high register: re-invert in an output register
            q = f"io_{pin}_q"
            lname = f"io_{pin}_lut"
            luts.append({"name": lname, "ins": [INV_OUT[net]], "out": f"io_{pin}_w", "init": [1, 0]})
            dffs.append({"name": f"io_{pin}_ff", "d": f"io_{pin}_w", "q": q, "c": None})
            fixed[lname] = tuple(IO_SLOT[pin])
            outs.append(pin)
            continue
        if direction == "input":
            q = f"io_{pin}_q"
            for l in luts:
                l["ins"] = [q if n_ == net else n_ for n_ in l["ins"]]
            for f in dffs:
                if f["d"] == net:
                    f["d"] = q
            lname = f"io_{pin}_lut"
            luts.append({"name": lname, "ins": [net], "out": f"io_{pin}_w", "init": [0, 1]})
            dffs.append({"name": f"io_{pin}_ff", "d": f"io_{pin}_w", "q": q, "c": None})
            fixed[lname] = tuple(IO_SLOT[pin])
            rt = IO[pin]["route"]
            ext[net] = (pin, tuple(IO_SLOT[pin]), rt["port"], rt["lines"])
        else:
            own = [f for f in dffs if f["q"] == net and f["name"] not in fixed and f["name"] not in USER_PLACED] if absorb else []
            if own:                              # already a register: place it at the LED's slot, no extra cycle
                fixed[own[0]["name"]] = tuple(IO_SLOT[pin])
                absorbed[pin] = own[0]["name"]
            else:                                # combinational output: insert an output register
                q = f"io_{pin}_q"
                lname = f"io_{pin}_lut"
                luts.append({"name": lname, "ins": [net], "out": f"io_{pin}_w", "init": [0, 1]})
                dffs.append({"name": f"io_{pin}_ff", "d": f"io_{pin}_w", "q": q, "c": None})
                fixed[lname] = tuple(IO_SLOT[pin])
            outs.append(pin)
    return fixed, ext, outs


# ---------------------------------------------------------------- front end
def synth(vfile, out_json):
    alu = "" if os.environ.get("PNR_NO_CARRY") else \
        f"read_verilog -lib {R}/tools/pnr/alukeep.v; "
    flow = (f"synth -flatten -top top -run begin:fine; chtype -set ALUKEEP t:$alu; synth -run fine: ; "
            if alu else "synth -flatten -top top; ")
    subprocess.run(["yosys", "-q", "-p", f"{alu}read_verilog {vfile}; {flow}dfflegalize -cell $_DFF_P_ 01; "
                    f"abc -lut 4; opt_clean -purge; write_json {out_json}"], check=True)
    m = json.load(open(out_json))["modules"]["top"]
    ports = {n: (p["direction"], p["bits"]) for n, p in m["ports"].items()}
    luts, dffs = [], []
    for name, c in m["cells"].items():
        if c["type"] == "$lut":
            w = int(c["parameters"]["WIDTH"], 2)
            init = c["parameters"]["LUT"][::-1]               # string is MSB first
            init = [int(ch) for ch in init.ljust(1 << w, "0")]
            luts.append({"name": name, "ins": c["connections"]["A"][:w], "out": c["connections"]["Y"][0], "init": init})
        elif c["type"] == "$_DFF_P_":
            qn = c["connections"]["Q"][0]
            init1 = False
            for nn in m["netnames"].values():          # Verilog initial value of this register
                if qn in nn["bits"]:
                    iv = nn.get("attributes", {}).get("init", "")
                    k = nn["bits"].index(qn)
                    init1 = init1 or (bool(iv) and iv[::-1][k:k+1] == "1")
            dffs.append({"name": name, "d": c["connections"]["D"][0], "q": c["connections"]["Q"][0], "c": c["connections"]["C"][0], "init1": init1})
        elif c["type"] == "ALUKEEP":
            luts.extend(alu_chain(name, c, m))
        else:
            sys.exit(f"pnr: unsupported cell {c['type']} ({name})")
    return ports, luts, dffs


def alu_chain(name, c, m):
    """Yosys $alu (Y = A + (B ^ BI) + CI) -> one arithmetic LE per bit, in chain order.
    Arithmetic-mode LE (from Quartus's own masks): cin takes datac's place, datad is left unconnected
    (reads 1), combout = mask[8 + a + 2b + 4cin], cout = mask[a + 2b + 4cin]. Quartus alternates the
    carry polarity along the chain: LE i's cout is inverted when i is odd, its cin when i >= 2 is even."""
    P = {k: int(v, 2) for k, v in c["parameters"].items()}
    W = P["Y_WIDTH"]
    used = collections.Counter()
    for cc in m["cells"].values():
        for k, v in cc["connections"].items():
            if cc["type"] not in ("ALUKEEP",) or True:
                used.update(b for b in v if not isinstance(b, str))
    for pp in m["ports"].values():
        used.update(b for b in pp["bits"] if not isinstance(b, str))
    if any(used[b] > 1 for b in c["connections"]["X"] if not isinstance(b, str)):
        sys.exit(f"pnr: {name}: $alu X output is used (only Y and the top carry-out are supported)")
    COs = c["connections"]["CO"]
    co_used = [k for k, b in enumerate(COs) if not isinstance(b, str) and used[b] > 1]
    mid_co = [k for k in co_used if k != W - 1]      # carry-out of a lower bit (signed compare): a second, shorter chain
    co_used = [k for k in co_used if k == W - 1]
    ext = lambda v, wid, sgn, i: v[i] if i < wid else (v[wid - 1] if sgn else "0")
    A, B = c["connections"]["A"], c["connections"]["B"]
    ci, bi = c["connections"]["CI"][0], c["connections"]["BI"][0]
    out = []
    bits = [(ext(A, P["A_WIDTH"], P["A_SIGNED"], i), ext(B, P["B_WIDTH"], P["B_SIGNED"], i)) for i in range(W)]
    allnets = [b for cc in m["cells"].values() for v in cc["connections"].values() for b in v if not isinstance(b, str)]
    nxt = [max(allnets + [0]) + 1000 + (zlib.crc32(name.encode()) & 0xffff) * 100]
    def newnet():
        nxt[0] += 1
        return nxt[0]
    bi_net = None
    if not isinstance(bi, str):                      # non-constant BI: b' = b ^ BI in a plain LUT per bit (no third operand port)
        bi_net = bi
        nb = []
        for i, (a_, b_) in enumerate(bits):
            y = newnet()
            if isinstance(b_, str):
                out.append({"name": f"{name}_bx{i}", "ins": [bi], "out": y, "init": [int(b_), 1 - int(b_)]})
            else:
                out.append({"name": f"{name}_bx{i}", "ins": [b_, bi], "out": y, "init": [0, 1, 1, 0]})
            nb.append((a_, y))
        bits = nb
        bi = "0"
    pre = None
    if not isinstance(ci, str):                      # non-constant CI: a leading LE (a = CI, b = 1, cin 0) puts CI on the carry line
        pre = {"name": f"{name}_ci", "ins": [ci], "out": newnet(), "init": None,
               "arith": {"chain": name, "i": 0, "a": ci, "b": "1", "bi": 0, "n": W + 1, "ci": 0, "cnet": None}}
        out.append(pre)
        ci = "0"
    off = 1 if pre else 0
    start, first_cin = 0, int(ci)
    a0, b0 = bits[0]
    # Like Quartus: when bit 0 has a constant operand, it is a plain LE and the chain starts at bit 1
    # with bit 0's carry as an ordinary input of the first chain LE (datac is free there).
    if os.environ.get("PNR_PEEL") and W > 1 and (isinstance(a0, str) or isinstance(b0, str)):
        x, kc = (b0, int(a0)) if isinstance(a0, str) else (a0, int(b0) ^ int(bi))
        if isinstance(x, str):                       # both constant
            x = None
        xv = None
        if x is not None:
            inv = int(bi) if x is b0 and not isinstance(b0, str) else 0
            # y0 = x' ^ kc ^ ci, carry1 = maj(x', kc, ci) with x' = x ^ inv
            init = [((v ^ inv) ^ kc ^ int(ci)) for v in (0, 1)]
            out.append({"name": f"{name}_b0", "ins": [x], "out": c["connections"]["Y"][0], "init": init})
            if kc and int(ci):
                first_cin = 1
            elif not kc and not int(ci):
                first_cin = 0
            else:                                    # carry1 = x' (one of kc, ci is 1)
                first_cin = ("net", x, inv)
            start = 1
    for i in range(start, W):
        a, b = bits[i]
        ins = [x for x in (a, b) if not isinstance(x, str)]
        if i == start and isinstance(first_cin, tuple):
            ins.append(first_cin[1])
        ins = list(dict.fromkeys(ins))
        out.append({"name": f"{name}_b{i}", "ins": ins, "out": c["connections"]["Y"][i], "init": None,
                    "arith": {"chain": name, "i": i - start + off, "a": a, "b": b, "bi": int(bi), "n": W - start + off + (1 if co_used else 0),
                              "ci": first_cin if i == start and not isinstance(first_cin, tuple) else 0,
                              "cnet": list(first_cin[1:]) if i == start and isinstance(first_cin, tuple) else None}})
    if co_used:                                      # top carry-out = sum bit of one more LE with a = b = 0
        ii = W - start + off
        out.append({"name": f"{name}_co", "ins": [], "out": COs[W - 1], "init": None,
                    "arith": {"chain": name, "i": ii, "a": "0", "b": "0", "bi": 0, "n": ii + 1, "ci": 0, "cnet": None}})
    for k in mid_co:
        sub = {"parameters": dict(c["parameters"]), "connections": dict(c["connections"]), "type": c["type"]}
        sub["parameters"]["Y_WIDTH"] = format(k + 1, "032b")
        sub["connections"]["Y"] = [newnet() for _ in range(k + 1)]
        sub["connections"]["X"] = ["0"] * (k + 1)
        sub["connections"]["CO"] = ["0"] * k + [COs[k]]
        for kk in ("A", "B"):
            sub["connections"][kk] = sub["connections"][kk][:k + 1]
            sub["parameters"][kk + "_WIDTH"] = format(len(sub["connections"][kk]), "032b")
        out.extend(alu_chain(f"{name}_c{k}", sub, m))
    if pre:
        for e in out:
            if e.get("arith"): e["arith"]["n"] = W + off + (1 if co_used else 0)
    return out


def arith_mask(lut, pm):
    """lut_mask of an arithmetic LE given the port map {net: 'dataa'|'datab'}"""
    ar = lut["arith"]
    i = ar["i"]
    cout_inv, cin_inv = i % 2 == 1, i >= 2 and i % 2 == 0
    m = 0
    for pa in (0, 1):
        for pb in (0, 1):
            for pc in (0, 1):
                val = {"dataa": pa, "datab": pb, "datac": pc}
                def v(x):
                    return int(x) if isinstance(x, str) else val[pm[x]]
                a, b = v(ar["a"]), v(ar["b"]) ^ ar["bi"]
                if i == 0:
                    cin = (v(ar["cnet"][0]) ^ ar["cnet"][1]) if ar.get("cnet") else ar["ci"]
                else:
                    cin = pc ^ cin_inv
                s_ = a ^ b ^ cin
                co = ((a & b) | (cin & (a ^ b))) ^ cout_inv
                idx = pa + 2 * pb + 4 * pc
                m |= co << idx
                m |= s_ << (8 + idx)
    return m


# ---------------------------------------------------------------- power-up high (NOT-gate push-back)
def push_back(ports, luts, dffs):
    """Cyclone IV registers power up at 0 and have no init bit (Quartus: "NOT Gate Push-Back"). A register
    with initial value 1 stores the inverted value: its D is inverted, every reader inverts it.
    Returns {output net -> True} for outputs that must be re-inverted by an inserted output register."""
    inv_out = {}
    by_out = {l["out"]: l for l in luts}
    fanout = collections.Counter(n_ for l in luts for n_ in l["ins"])
    fanout.update(f["d"] for f in dffs)
    outnets = {b for (dirn, bits) in ports.values() if dirn == "output" for b in bits}
    ints = [n_ for l in luts for n_ in l["ins"] + [l["out"]] if isinstance(n_, int)] + [x for f in dffs for x in (f["d"], f["q"]) if isinstance(x, int)]
    nid = [max(ints + [0]) + 500000]
    for f in [f for f in dffs if f.get("init1")]:
        q, qs = f["q"], f"{f['name']}_qn"          # qs: the stored (inverted) value
        f["q"] = qs; f["q_orig"] = q
        qi = None                                   # shared inverter for arithmetic readers (no LUT table to fold into)
        for l in list(luts):                        # readers: invert that input in the LUT
            if q not in l["ins"]:
                continue
            if l["init"] is None:                   # arithmetic LE: read ~qs through an inverting LUT
                if qi is None:
                    nid[0] += 1                     # arithmetic fields treat strings as constants: use a fresh integer net
                    qi = {"name": f"{f['name']}_qinv", "ins": [qs], "out": nid[0], "init": [1, 0]}
                    luts.append(qi)
                l["ins"] = [qi["out"] if n_ == q else n_ for n_ in l["ins"]]
                ar = l.get("arith") or {}
                for k in ("a", "b"):
                    if ar.get(k) == q:
                        ar[k] = qi["out"]
                if ar.get("cnet") and ar["cnet"][0] == q:
                    ar["cnet"] = [qi["out"]] + list(ar["cnet"][1:])
                continue
            for j, n_ in enumerate(l["ins"]):
                if n_ == q:
                    l["ins"][j] = qs
                    l["init"] = [l["init"][i ^ (1 << j)] for i in range(len(l["init"]))]
        for g in dffs:                              # registers copying it: inverting route-through
            if g is not f and g["d"] == q:
                nl = {"name": f"{g['name']}_inv", "ins": [qs], "out": f"{g['name']}_invw", "init": [1, 0]}
                luts.append(nl); g["d"] = nl["out"]
        d = f["d"]                                  # D side: store ~D
        if d == q:                                  # x <= x (holds): stored value holds too
            f["d"] = qs
        elif d in by_out and fanout[d] == 1 and by_out[d]["init"] is not None:
            by_out[d]["init"] = [1 - v for v in by_out[d]["init"]]
        else:
            nl = {"name": f"{f['name']}_dinv", "ins": [d], "out": f"{f['name']}_dinvw", "init": [1, 0]}
            luts.append(nl); f["d"] = nl["out"]
        if q in outnets:                            # an output reads x: re-invert in an output register
            inv_out[q] = qs
        f["init1"] = False
    return inv_out


# ---------------------------------------------------------------- pack
def pack(ports, luts, dffs):
    """LEs: {'lut': lut or None, 'ff': dff or None}. A DFF joins the LUT that drives its D."""
    by_out = {l["out"]: l for l in luts}
    used = set()
    les = []
    for f in dffs:
        l = by_out.get(f["d"])
        if l is not None and l["name"] not in used:
            used.add(l["name"])
            les.append({"lut": l, "ff": f})
        else:                                   # route-through LUT: out = in0
            les.append({"lut": {"name": f["name"] + "_rt", "ins": [f["d"]], "out": None, "init": [0, 1]}, "ff": f})
    for l in luts:
        if l["name"] not in used:
            les.append({"lut": l, "ff": None})
    for i, e in enumerate(les):
        e["id"] = i
    return les


def drivers(les):
    """net -> (le id, 'comb' | 'reg')"""
    d = {}
    for e in les:
        if e["lut"]["out"] is not None:
            d[e["lut"]["out"]] = (e["id"], "comb")
        if e["ff"]:
            d[e["ff"]["q"]] = (e["id"], "reg")
    return d


# ---------------------------------------------------------------- place
def _netnames():
    try:
        nn = json.load(open(SYNTH_JSON))["modules"]["top"]["netnames"]
        return {b: n for n, v in nn.items() for b in v["bits"] if not n.startswith("$")}
    except Exception:
        return {}


def place(les, labs, fixed_names, seed, init=None, noft=False):
    """init (FT pass 2): start from this placement, skip stage 1 (LABs stay), stage 2 + repair + polish only;
    noft: no further feed-throughs (every crossing needs a direct hop)."""
    rnd = random.Random(seed)
    _NN = _netnames()
    drv = drivers(les)
    slots = [(x, y, n) for (x, y) in labs for n in range(0, 32, 2)]
    fixed = {e["id"]: fixed_names[e["lut"]["name"]] for e in les if e["lut"]["name"] in fixed_names}
    fixed.update({e["id"]: fixed_names[e["ff"]["name"]] for e in les if e["ff"] and e["ff"]["name"] in fixed_names})
    if any(tuple(v) != (LED_LAB[0], LED_LAB[1], LED_LE) for v in fixed.values()) and not os.environ.get("PNR_NO_IO_RESERVE"):   # bundle in use (--place alone also lands here: opt out for clk/LED0-only designs)
        reserved = {tuple(v) for p, v in IO_SLOT.items() if p != "A15"} - set(fixed.values())
        slots = [s_ for s_ in slots if s_ not in reserved]
    # carry chains: contiguous runs N0 -> N30, then on into N0 of the LAB below (y - 1); placed first
    chains = collections.defaultdict(list)
    for e in les:
        if e["lut"].get("arith"):
            chains[e["lut"]["arith"]["chain"]].append(e)
    slotset, labset = set(slots), set(labs)
    def seq(start, L):
        x, y, n = start
        out = []
        for _ in range(L):
            out.append((x, y, n))
            n += 2
            if n > 30:
                n, y = 0, y - 1
        return out
    ufixed = set(fixed)                                  # user / pin placed LEs (never moved)
    for cname, ces in (sorted(chains.items(), key=lambda kv: -len(kv[1])) if init is None else []):
        ces.sort(key=lambda e: e["lut"]["arith"]["i"])
        taken = {v: k for k, v in fixed.items()}
        best = None
        starts = sorted(slotset | set(fixed.values()), key=lambda t: (-t[1], t[2]))
        if os.environ.get("PNR_CHAIN_SHUFFLE"):            # unpinned designs: vary chain positions per seed
            rnd.shuffle(starts)
        for start in starts:
            sq = seq(start, len(ces))
            ok = sq[-1][2] != 30 and all((t[0], t[1]) in labset for t in sq)
            for e, t in zip(ces, sq):
                if not ok:
                    break
                if e["id"] in fixed:
                    ok = fixed[e["id"]] == t
                elif t in taken or t not in slotset:
                    ok = False
            if ok:
                best = sq
                break
        if best is None:
            print(f"pnr: no room for carry chain {cname[-12:]} ({len(ces)} LEs) with these fixed slots")
            return None, 10 ** 6
        for e, t in zip(ces, best):
            fixed[e["id"]] = t
    if init is not None:
        for ces in chains.values():
            ces.sort(key=lambda e: e["lut"]["arith"]["i"])
            for e in ces:
                fixed[e["id"]] = tuple(init[e["id"]])
    free = [s for s in slots if s not in fixed.values()]
    others = [e["id"] for e in les if e["id"] not in fixed]
    if len(others) > len(free):
        sys.exit(f"pnr: {len(les)} LEs do not fit {len(slots)} slots")
    rnd.shuffle(free)
    pos = dict(fixed)
    for i, e in zip(others, free):
        pos[i] = e
    if init is not None:
        pos = {i: tuple(v) for i, v in init.items()}
    sinks = collections.defaultdict(list)              # net -> LE ids reading it
    for e in les:
        for net in e["lut"]["ins"]:
            sinks[net].append(e["id"])
    lab_of = lambda i: pos[i][:2]

    SHUFC = bool(os.environ.get("PNR_CHAIN_SHUFFLE"))
    ST = [1 if SHUFC else 2]                   # stage 1 (unpinned designs): LAB assignment only, LE positions ignored
    VIA = {}                                   # FT: (s, t) -> intermediate LABs M of the set with hops s -> M -> t
    FTB = {}                                   # FT: (M, t) -> hop buffers whose LE slot can host a feed-through
    if FT:
        fxs = {pos[i] for i in ufixed}         # user / pin placed LEs (e.g. LED slots) never make room
        FTB.update({k: {b for b in v if (k[0][0], k[0][1], b - b % 2) in slotset and (k[0][0], k[0][1], b - b % 2) not in fxs}
                    for k, v in list(EREACH.items()) if k[0] in labset and k[1] in labset})
        for a_ in labs:
            for b_ in labs:
                if a_ != b_:
                    VIA[(a_, b_)] = [m_ for m_ in labs if m_ not in (a_, b_) and EREACH.get((a_, m_)) and FTB.get((m_, b_))]
    BAD = [0]                                  # FT: unresolved crossings + buffer overflow of the last cost() call
    CAP = collections.Counter(s_[:2] for s_ in slotset)   # FT: slots per LAB; feed-throughs need a free one
    FREE = collections.Counter()
    def ftc(s, t, n_, xcnt):
        """FT mode: cost of reaching t from s through one feed-through LE, None if impossible"""
        if ST[0] == 1:
            vs = [m_ for m_ in VIA.get((s, t), []) if FREE[m_] > 0]
            if vs:
                FREE[vs[0]] -= 1
                xcnt[(s, vs[0])] += 1; xcnt[(vs[0], t)] += 1
                return 20 + FTC
            if False and VIA.get((s, t)):
                xcnt[(s, VIA[(s, t)][0])] += 1; xcnt[(VIA[(s, t)][0], t)] += 1
                return 20 + FTC
            return None
        if FTB.get((s, t)) and FREE[s] > 0:   # fan-out copy in s on a slot whose buffer has the hop
            FREE[s] -= 1
            xcnt[(s, t)] += 1
            return 20 + FTC
        for m_ in VIA.get((s, t), []):
            if EREACH[(s, m_)] & {n_, n_ + 1} and FREE[m_] > 0:
                FREE[m_] -= 1
                xcnt[(s, m_)] += 1; xcnt[(m_, t)] += 1
                return 20 + FTC
        if VIA.get((s, t)):
            BAD[0] += 1
            return 300                         # 2-hop exists, but not from this LE's buffers
        return None
    SATP = bool(os.environ.get("PNR_SATPLACE")); SATIN = int(os.environ.get("PNR_SATIN", "8"))
    LCAP = {}                                  # (source LAB, dest LAB) -> number of different destination lines of the decoded chains
    if SATP:
        ln_ = collections.defaultdict(set)
        for rts in CHAINS.values():
            for rt in rts:
                ln_[((rt[0][1], rt[0][2]), (rt[-1][1], rt[-1][2]))].add(rt[-1][3])
        LCAP = {k: len(v) for k, v in ln_.items()}
    def cost():
        c = 0
        BAD[0] = 0
        if FT:
            FREE.clear(); FREE.update(CAP)
            FREE.subtract(collections.Counter(p_[:2] for p_ in pos.values()))
        cross = collections.Counter()
        xcnt = collections.Counter()
        for net, rd in sinks.items():
            if net not in drv:
                continue
            s = lab_of(drv[net][0])
            for t in {lab_of(i) for i in rd}:
                if t == s:
                    continue
                dy = t[1] - s[1]
                n_ = pos[drv[net][0]][2]
                if FT:
                    if EREACH.get((s, t), set()) & {n_, n_ + 1} or (ST[0] == 1 and EREACH.get((s, t))):
                        xcnt[(s, t)] += 1
                        c += 20
                        continue
                    f_ = ftc(s, t, n_, xcnt) if not noft else None
                    c += 1000 if f_ is None else f_
                    BAD[0] += f_ is None
                    continue
                if SHUFC and REACH.get((s, t)):
                    xcnt[(s, t)] += 1
                if ST[0] == 1 and REACH.get((s, t)):
                    c += 20
                    continue
                if REACH.get((s, t), set()) & {n_, n_ + 1}:
                    c += 20                            # a decoded R4/C4 route exists from this LE's buffers
                    continue
                if SHUFC and REACH.get((s, t)) and s[0] == t[0] == 38 and abs(dy) == 1 and not PROVEN and n_ == (30 if dy == -1 else 0):
                    xcnt[(s, t)] -= 1                  # 6t: the direct vertical link fits this LE; a decoded C4 route between the same
                    cross[(s, t)] += 1                 # LABs (codes repeat every 4 rows) is no reason to reject it
                    c += 10
                    continue
                if SHUFC and REACH.get((s, t)):
                    c += 300; BAD[0] += 1              # a decoded route exists, but from other LE positions
                    continue
                if t[0] != s[0] or abs(dy) != 1 or (PROVEN and s[0] != 38):
                    c += 1000; BAD[0] += 1             # no decoded path at all
                else:
                    cross[(s, t)] += 1
                    c += 10
                    # decoded vertical links: down via buffer I30 (LE N30), up via buffer I1 (LE N0)
                    need = 30 if dy == -1 else 0
                    if pos[drv[net][0]][2] != need and ST[0] == 2:
                        c += 500; BAD[0] += 1
        if FT:                                 # one net per buffer (column-38 vertical links included)
            ov = sum(v - len(EREACH[k]) for k, v in xcnt.items() if v > len(EREACH[k]))
            BAD[0] += ov
            return c + 1000 * ov
        ov = sum(v - 1 for v in cross.values() if v > 1) + sum(v - len(REACH[k]) for k, v in xcnt.items() if v > len(REACH[k]))
        BAD[0] += ov
        if SATP:                               # 6t: prefer LAB pairs with many chains, keep the number of foreign nets per LAB low
            inn = collections.Counter()
            for k, v in list(xcnt.items()) + list(cross.items()):
                cap = LCAP.get(k, 1); inn[k[1]] += v
                c += v * (0 if cap >= 7 else 60) + 30 * max(0, v - cap // 2) ** 2
            c += sum(15 * max(0, v - SATIN) ** 2 for v in inn.values())
        c += sum(1000 * (v - 1) for v in cross.values() if v > 1)   # one link per direction
        c += sum(1000 * (v - len(REACH[k])) for k, v in xcnt.items() if v > len(REACH[k]))   # one net per buffer
        return c

    cur = cost()
    T = float(os.environ.get('PNR_T0', '2000'))     # high enough to cross the 500/1000 penalties early
    movable = others
    occupied = {v: k for k, v in pos.items()}
    SHUF = bool(os.environ.get("PNR_CHAIN_SHUFFLE"))
    mchains = [[e["id"] for e in ces] for ces in chains.values() if not any(e["id"] in ufixed for e in ces)] if SHUF else []
    movset = set(movable)
    if init is not None:
        ST[0] = 2
    for it in range(int(os.environ.get('PNR_ITERS', '40000')) if (movable or mchains) and init is None else 0):
        if mchains and (not movable or rnd.random() < 0.08):     # move a whole carry chain (unpinned designs)
            C = rnd.choice(mchains)
            sq = seq(rnd.choice(slots), len(C))
            if sq[-1][2] == 30 or not all(t in slotset for t in sq):
                continue
            occ = [occupied.get(t) for t in sq]
            if any(o is not None and o not in C and o not in movset for o in occ):
                continue
            olds = [pos[i] for i in C]
            spare = [t for t in olds if t not in sq]
            disp = [o for o in occ if o is not None and o not in C]
            saved = {i: pos[i] for i in C + disp}
            for i, t in zip(C, sq):
                pos[i] = t
            for o, t in zip(disp, spare):
                pos[o] = t
            new = cost()
            if new <= cur or rnd.random() < math.exp((cur - new) / T):
                cur = new
                for i in saved:
                    occupied.pop(saved[i], None)
                for i in saved:
                    occupied[pos[i]] = i
            else:
                pos.update(saved)
            T = max(0.5, T * (1 - 12.0 / int(os.environ.get('PNR_ITERS', '40000'))))
            continue
        a = rnd.choice(movable)
        sb = rnd.choice((slots if SHUF else free) + [pos[a]])
        b = occupied.get(sb)
        if b is not None and b in fixed:
            continue
        sa = pos[a]
        pos[a] = sb
        if b is not None:
            pos[b] = sa
        new = cost()
        if new <= cur or rnd.random() < math.exp((cur - new) / T):
            cur = new
            occupied.pop(sa, None); occupied.pop(sb, None)
            occupied[sb] = a
            if b is not None:
                occupied[sa] = b
        else:
            pos[a] = sa
            if b is not None:
                pos[b] = sb
        T = max(0.5, T * (1 - 12.0 / int(os.environ.get('PNR_ITERS', '40000'))))
    if SHUF:                                     # stage 2: LE positions inside the chosen LABs
        ST[0] = 2
        cur = cost(); T = 300.0
        n2 = int(os.environ.get('PNR_ITERS', '40000')) // 2
        if os.environ.get("PNR_SATPLACE"):       # 6t: LAB assignment only, the rest is solved by SAT
            ST[0] = 1; cost(); LASTBAD[0] = BAD[0]; PCOST[:] = [cost, BAD, movable]; return pos, cost()
        for it in range(n2 if movable else 0):
            if mchains and rnd.random() < 0.1:   # chains may still shift (their N decides buffer indices)
                C = rnd.choice(mchains)
                sq = seq(rnd.choice(slots), len(C))
                if sq[-1][2] == 30 or not all(t in slotset for t in sq):
                    continue
                occ = [occupied.get(t) for t in sq]
                if any(o is not None and o not in C and o not in movset for o in occ):
                    continue
                olds = [pos[i] for i in C]
                spare = [t for t in olds if t not in sq]
                disp = [o for o in occ if o is not None and o not in C]
                saved = {i: pos[i] for i in C + disp}
                for i, t in zip(C, sq):
                    pos[i] = t
                for o, t in zip(disp, spare):
                    pos[o] = t
                new = cost()
                if new <= cur or rnd.random() < math.exp((cur - new) / T):
                    cur = new
                    for i in saved:
                        occupied.pop(saved[i], None)
                    for i in saved:
                        occupied[pos[i]] = i
                else:
                    pos.update(saved)
                continue
            a = rnd.choice(movable)
            sa = pos[a]
            sb = (sa[0], sa[1], 2 * rnd.randrange(16))
            if sb not in slotset:
                continue
            b = occupied.get(sb)
            if b == a or (b is not None and b not in movset):
                continue
            pos[a] = sb
            if b is not None:
                pos[b] = sa
            new = cost()
            if new <= cur or rnd.random() < math.exp((cur - new) / T):
                cur = new
                occupied.pop(sa, None); occupied.pop(sb, None); occupied[sb] = a
                if b is not None:
                    occupied[sa] = b
            else:
                pos[a] = sa
                if b is not None:
                    pos[b] = sb
            T = max(0.5, T * (1 - 12.0 / n2))
    if os.environ.get("PNR_DEBUGCOST"):
        for net, rd in sinks.items():
            if net in drv:
                s_ = lab_of(drv[net][0]); n_ = pos[drv[net][0]][2]
                for t in {lab_of(i) for i in rd} - {s_}:
                    if not REACH.get((s_, t), set()) & {n_, n_ + 1}:
                        print("pnr: violating net", net, _NN.get(net, ""), "from", pos[drv[net][0]], "to", t, "reach", sorted(REACH.get((s_, t), [])), file=sys.stderr)
    def chain_shift(C, st):
        """move chain C to start st (displacing movable LEs into its old slots); returns undo dict or None"""
        sq = seq(st, len(C))
        if sq[-1][2] == 30 or not all(t in slotset for t in sq):
            return None
        occ = [occupied.get(t) for t in sq]
        if any(o is not None and o not in C and o not in movset for o in occ):
            return None
        olds = [pos[i] for i in C]
        spare = [t for t in olds if t not in sq]
        disp = [o for o in occ if o is not None and o not in C]
        saved = {i: pos[i] for i in C + disp}
        for i in saved:
            occupied.pop(saved[i], None)
        for i, t in zip(C, sq):
            pos[i] = t
        for o, t in zip(disp, spare):
            pos[o] = t
        for i in saved:
            occupied[pos[i]] = i
        return saved
    def undo(saved):
        for i in saved:
            occupied.pop(pos[i], None)
        pos.update(saved)
        for i in saved:
            occupied[pos[i]] = i
    def put(a, sb):
        """move LE a to slot sb (swap with a movable occupant); returns undo dict or None"""
        b = occupied.get(sb)
        if b == a:
            return {}
        if b is not None and b not in movset:
            return None
        saved = {a: pos[a]} | ({b: pos[b]} if b is not None else {})
        sa = pos[a]
        occupied.pop(sa, None); occupied.pop(sb, None)
        pos[a] = sb; occupied[sb] = a
        if b is not None:
            pos[b] = sa; occupied[sa] = b
        return saved
    if FT:
        cost()
    if SHUF and (BAD[0] > 0 if FT else cur >= 300):   # repair: put each hop source on a slot whose buffer has the hop,
        for net, rd in list(sinks.items()):      # shifting a carry chain out of the way when needed
            if net not in drv or drv[net][0] not in movset:
                continue
            d_ = drv[net][0]
            for t in {lab_of(i) for i in rd} - {lab_of(d_)}:
                if (EREACH if FT else REACH).get((lab_of(d_), t), set()) & {pos[d_][2], pos[d_][2] + 1}:
                    continue
                done = False
                # FT: also slots whose buffer reaches an intermediate LAB of a 2-hop path to t
                rlist = list(REACH.items()) if not FT else \
                    [((s_, t), EREACH.get((s_, t), set()) | set().union(*[EREACH[(s_, m_)] for m_ in VIA.get((s_, t), [])]))
                     for s_ in labs if s_ != t]
                for (s_, t_), bufs in rlist:
                    if t_ != t or s_ not in labset or done:
                        continue
                    for bf in sorted(bufs):
                        sl = (s_[0], s_[1], bf - bf % 2)
                        if sl not in slotset or done:
                            continue
                        owner = occupied.get(sl)
                        Cs = [C for C in mchains if owner in C]
                        tries = [None] if not Cs else [st for st in slots]
                        for st in tries:
                            u1 = chain_shift(Cs[0], st) if Cs else {}
                            if u1 is None or occupied.get(sl) in (Cs[0] if Cs else []):
                                if u1:
                                    undo(u1)
                                continue
                            u2 = put(d_, sl)
                            if u2 is None:
                                undo(u1); continue
                            new = cost()
                            if new < cur:
                                cur = new; done = True; break
                            undo(u2); undo(u1)
    if FT:
        cost()
    if SHUF and (BAD[0] > 0 if FT else cur >= 300):   # polish: greedy pair swaps of movable LEs over all slots
        improved = True
        rounds = 0
        while improved and (cur >= 1 if FT else cur >= 300) and rounds < 6:
            improved = False; rounds += 1
            for C in mchains:                    # every start for every movable chain
                for st in slots:
                    sq = seq(st, len(C))
                    if sq[-1][2] == 30 or not all(t in slotset for t in sq):
                        continue
                    occ = [occupied.get(t) for t in sq]
                    if any(o is not None and o not in C and o not in movset for o in occ):
                        continue
                    olds = [pos[i] for i in C]
                    spare = [t for t in olds if t not in sq]
                    disp = [o for o in occ if o is not None and o not in C]
                    saved = {i: pos[i] for i in C + disp}
                    for i, t in zip(C, sq):
                        pos[i] = t
                    for o, t in zip(disp, spare):
                        pos[o] = t
                    new = cost()
                    if new < cur or (new == cur and rnd.random() < 0.3):   # sideways chain shifts free LE slots
                        improved = improved or new < cur; cur = new
                        for i in saved:
                            occupied.pop(saved[i], None)
                        for i in saved:
                            occupied[pos[i]] = i
                    else:
                        pos.update(saved)
            for a in movable:
                for sb in slots:
                    b = occupied.get(sb)
                    if b == a or (b is not None and b not in movset):
                        continue
                    sa = pos[a]; pos[a] = sb
                    if b is not None:
                        pos[b] = sa
                    new = cost()
                    if new < cur:
                        cur = new; improved = True
                        occupied.pop(sa, None); occupied.pop(sb, None); occupied[sb] = a
                        if b is not None:
                            occupied[sa] = b
                    else:
                        pos[a] = sa
                        if b is not None:
                            pos[b] = sb
    if FT:
        ST[0] = 2
        cur = cost()
        LASTBAD[0] = BAD[0]
        if os.environ.get("PNR_DEBUGCOST") and BAD[0]:
            for net, rd in sinks.items():
                if net in drv:
                    s_ = lab_of(drv[net][0]); n_ = pos[drv[net][0]][2]
                    for t in {lab_of(i) for i in rd} - {s_}:
                        if REACH.get((s_, t), set()) & {n_, n_ + 1}:
                            continue
                        f_ = ftc(s_, t, n_, collections.Counter())
                        if f_ is None or f_ >= 300:
                            print("pnr: FT unresolved net", net, "from", pos[drv[net][0]], "to", t, "direct", sorted(REACH.get((s_, t), [])),
                                  "via", [(m_, sorted(REACH[(s_, m_)])) for m_ in VIA.get((s_, t), [])], file=sys.stderr)
            cost()
    if not FT:
        ST[0] = 2; cur = cost(); LASTBAD[0] = BAD[0]
    return pos, cur


LASTBAD = [0]
PCOST = []                                      # 6t: cost function, violation counter and movable LEs of the last placement


def crossings(les, pos):
    """[(net, driver id, source LAB, dest LAB)] for every net crossing LABs"""
    drv = drivers(les)
    out = []
    sinks = collections.defaultdict(set)
    for e in les:
        for net in e["lut"]["ins"]:
            sinks[net].add(tuple(pos[e["id"]][:2]))
    for net, ts in sinks.items():
        if net not in drv or net in EXT:
            continue
        s = tuple(pos[drv[net][0]][:2])
        for t in sorted(ts - {s}):
            out.append((net, drv[net][0], s, t))
    return out


def rename_input(lut, old, new):
    lut["ins"] = [new if n_ == old else n_ for n_ in lut["ins"]]
    ar = lut.get("arith")
    if ar:
        for k in ("a", "b"):
            if ar[k] == old:
                ar[k] = new
        if ar.get("cnet") and ar["cnet"][0] == old:
            ar["cnet"][0] = new


def insert_feedthroughs(les, pos, labs, fixed_ids):
    """FT mode: materialise one comb feed-through LE per crossing (net, S -> T) that has no direct hop from the
    driver's buffers. Returns (les, pos, fts) on new copies, or None if some crossing can't be served."""
    import copy
    les = copy.deepcopy(les); pos = dict(pos)
    slots = {(x, y, n) for (x, y) in labs for n in range(0, 32, 2)}
    reserved = set() if os.environ.get("PNR_NO_IO_RESERVE") else \
        {tuple(v) for p, v in IO_SLOT.items() if p != "A15"} - set(pos.values())   # pin slots stay free (as in place())
    chain_ids = {e["id"] for e in les if e["lut"].get("arith")}
    def occupant():
        return {v: k for k, v in pos.items()}
    def direct_ok(i):
        """every crossing driven by LE i still has its exact direct hop (or is a column-38 vertical link)"""
        for net, d_, s, t in crossings(les, pos):
            if d_ != i:
                continue
            n_ = pos[i][2]
            if EREACH.get((s, t), set()) & {n_, n_ + 1}:
                continue
            return False
        return True
    def grab(lab, bufs):
        """a slot of lab whose LE buffers include one of bufs: free, or freed by moving a movable plain LE
        to a free slot of the same LAB (only if that LE's own hops stay exact)"""
        occ = occupant()
        cands = sorted({(lab[0], lab[1], b - b % 2) for b in bufs} & slots - reserved)
        for sl in cands:
            if sl not in occ:
                return sl
        for sl in cands:
            o = occ[sl]
            if o in fixed_ids or o in chain_ids:
                continue
            for fr in sorted(s_ for s_ in slots - reserved if s_[:2] == lab and s_ not in occ):
                old = pos[o]; pos[o] = fr
                if direct_ok(o):
                    return sl
                pos[o] = old
        return None
    fts = []
    todo = []
    for net, d_, s, t in crossings(les, pos):
        n_ = pos[d_][2]
        if EREACH.get((s, t), set()) & {n_, n_ + 1}:
            continue
        todo.append((net, d_, s, t))
    if len(todo) > FT:
        if os.environ.get("PNR_VERBOSE"):
            print(f"pnr: {len(todo)} crossings need a feed-through (limit PNR_FEEDTHRU={FT})")
        return None
    for net, d_, s, t in todo:
        n_ = pos[d_][2]
        sl, via = None, None
        if EREACH.get((s, t)):                          # fan-out copy inside the source LAB
            sl, via = grab(s, EREACH[(s, t)]), s
        if sl is None:
            for m_ in labs:
                if m_ in (s, t) or not (EREACH.get((s, m_), set()) & {n_, n_ + 1}) or not EREACH.get((m_, t)):
                    continue
                sl = grab(m_, EREACH[(m_, t)])
                if sl is not None:
                    via = m_
                    break
        if sl is None and RELAX[0]:                    # pass 1 only: any free slot of a feasible host LAB;
            occ = occupant()                           # pass 2 (in-LAB moves) puts it on a hop buffer
            for m_ in ([s] if EREACH.get((s, t)) else []) + [m_ for m_ in labs if m_ not in (s, t) and
                                                           EREACH.get((s, m_), set()) & {n_, n_ + 1} and EREACH.get((m_, t))]:
                fr = sorted(x_ for x_ in slots - reserved if x_[:2] == m_ and x_ not in occ)
                if fr:
                    sl, via = fr[0], m_
                    break
        if sl is None:
            if os.environ.get("PNR_VERBOSE"):
                print(f"pnr: no feed-through slot for net {net} {pos[d_]} -> {t}; copy bufs {sorted(EREACH.get((s, t), []))}, "
                      f"via {[(m_, sorted(EREACH.get((s, m_), [])), sorted(EREACH.get((m_, t), []))) for m_ in labs if m_ not in (s, t)]}")
            return None
        k = len(fts)
        fid = len(les)
        onet = f"{net}_ft{k}"
        les.append({"lut": {"name": f"ft{k}", "ins": [net], "out": onet, "init": [0, 1], "ft": True}, "ff": None, "id": fid})
        pos[fid] = sl
        for e in les[:-1]:
            if tuple(pos[e["id"]][:2]) == t and net in e["lut"]["ins"]:
                rename_input(e["lut"], net, onet)
        fts.append({"id": fid, "net": str(net), "out": onet, "slot": list(sl), "src": list(pos[d_]), "dst_lab": list(t),
                    "kind": "copy" if via == s else "via"})
    return les, pos, fts


FTS = []
RELAX = [False]


# ---------------------------------------------------------------- route
EXT = {}                                       # pin net -> (pin, slot, port, lines); set by main()
ADD_IO_ABSORBED = {}                           # output pin -> design FF placed at its slot
INV_OUT = {}                                   # output net of a power-up-high register -> stored net
INVERTED_PINS = set()                          # output pins inverted in the I/O cell (fuzz/io_out_invert.json)


def route_sat(lab_les, pos, options, owner):
    """6t: input ports and paths of every LE as one SAT problem (yices-sat). Returns ([(LE id, net, port, option)], None) or
    (None, LABs that are unroutable on their own; [] = only together)."""
    def solve_(labs_):
        V, cl, own, pick = [0], [], collections.defaultdict(dict), []
        def new():
            V[0] += 1; return V[0]
        def R_(k, v):
            if v not in own[k]:
                x = new()
                cl.extend([-x, -y] for y in own[k].values())
                own[k][v] = x
            return own[k][v]
        for k, v in owner.items():
            cl.append([R_(k, v)])
        for lab in labs_:
            for e in lab_les[lab]:
                n = pos[e["id"]][2]; ar_ = e["lut"].get("arith")
                pset = (["datad", "datac"] if e["lut"].get("ft") else PORTS) if not ar_ else ["dataa", "datab"]
                used = collections.defaultdict(list)
                for net in dict.fromkeys(e["lut"]["ins"]):
                    ch = []
                    for port in pset:
                        pv = new(); ch.append(pv); used[port].append(pv); ov = []
                        for o in options(lab, n, port, net):
                            x = new(); ov.append(x); pick.append((x, e["id"], net, port, o, pv))
                            cl.extend([-x, R_(k, v)] for k, v in o[1])
                        cl.append([-pv] + ov)
                    cl.append(ch)
                    cl.extend([-a_, -b_] for a_, b_ in itertools.combinations(ch, 2))
                for vs in used.values():
                    cl.extend([-a_, -b_] for a_, b_ in itertools.combinations(vs, 2))
        txt = f"p cnf {V[0]} {len(cl)}\n" + "".join(" ".join(map(str, c)) + " 0\n" for c in cl)
        with tempfile.NamedTemporaryFile("w", suffix=".cnf") as f:
            f.write(txt); f.flush()
            out = subprocess.run([shutil.which("yices-sat") or YSAT, "--model", f.name], capture_output=True, text=True, timeout=600).stdout
        if "unsat" in out.lower() or "sat" not in out.lower():
            return None
        T = {int(t) for l in out.splitlines() for t in l.replace("v ", " ").split() if re.fullmatch(r"-?\d+", t)}
        got, done = [], set()
        for x, eid, net, port, o, pv in pick:
            if x in T and pv in T and (eid, net) not in done:
                done.add((eid, net)); got.append((eid, net, port, o))
        assert len(done) == len({(q[1], q[2]) for q in pick}), "incomplete SAT model"
        return got
    r = solve_(list(lab_les))
    return (r, None) if r is not None else (None, [l for l in lab_les if solve_([l]) is None])


def sat_repair(les, pos, labs, fixed_names, tmax, rnd):
    """6t: move / swap LEs between LABs until every LAB, then the whole design, is routable (pos is the annealer's own dict)."""
    cost, BAD, movable = PCOST; t0 = time.time(); T_ = float(os.environ.get("PNR_SATTMO", "120"))
    fails = lambda: {tuple(l) for l in labs if not sat_place_route(les, pos, fixed_names, 20, {tuple(l)})}
    bad = fails(); mv = set(movable); last = len(bad); n = 0
    while time.time() - t0 < tmax:
        if not bad:
            r_ = sat_place_route(les, pos, fixed_names, T_)
            if r_:
                return r_
        pool = [i for i in movable if not bad or tuple(pos[i][:2]) in bad]
        occ = {tuple(v): k for k, v in pos.items()}; cand = []
        for _ in range(150):
            i = rnd.choice(pool); l = rnd.choice(labs); sb = (*l, 2 * rnd.randrange(16)); j = occ.get(sb)
            if tuple(l) == tuple(pos[i][:2]) or j in (i,) or (j is not None and j not in mv):
                continue
            sa = pos[i]; pos[i] = sb
            if j is not None: pos[j] = sa
            c = cost()
            if not BAD[0]: cand.append((c + rnd.random() * 60, i, sa, j, sb))
            pos[i] = sa
            if j is not None: pos[j] = sb
        if not cand:
            continue
        _, i, sa, j, sb = min(cand); pos[i] = sb
        if j is not None: pos[j] = sa
        nb = fails(); n += 1
        if len(nb) <= len(bad) or rnd.random() < 0.05:
            bad = nb
            if len(bad) != last:
                last = len(bad); print(f"pnr:   repair step {n}: {last} LABs fail alone, {time.time() - t0:.0f} s", flush=True)
        else:
            pos[i] = sa
            if j is not None: pos[j] = sb
    print(f"pnr:   repair gave up after {n} steps, {len(bad)} LABs fail alone", flush=True)


def sat_place_route(les, pos, fixed_names, tmo=120, only=None):
    """6t: PNR_SATPLACE: the annealer only chooses the LAB of every LE; slot inside the LAB, input ports, buffers, local lines and
    inter-LAB chains are solved together (yices-sat). Carry chains and user/pin placed LEs stay where they are.
    Returns (new pos, port maps, hops) or None (UNSAT or time-out)."""
    drv = drivers(les); byid = {e["id"]: e for e in les}; nv = [0]; cl = []
    def new():
        nv[0] += 1; return nv[0]
    def amo(v):
        if len(v) <= 6:
            cl.extend([-a_, -b_] for a_, b_ in itertools.combinations(v, 2)); return
        c_ = None                                 # sequential at-most-one
        for x in v:
            if c_ is None:
                c_ = new(); cl.append([-x, c_]); continue
            n_ = new(); cl.extend(([-x, -c_], [-c_, n_], [-x, n_])); c_ = n_
    lab_of = {i: tuple(p_[:2]) for i, p_ in pos.items()}
    labs = sorted(set(lab_of.values()))
    stay = {e["id"] for e in les if e["lut"].get("arith") or e["lut"]["name"] in fixed_names or (e["ff"] and e["ff"]["name"] in fixed_names)}
    taken = {tuple(pos[i]) for i in stay}
    S = {}                                        # (LE, slot) -> var
    for e in les:
        i = e["id"]
        if i in stay:
            S[(i, pos[i][2])] = new(); cl.append([S[(i, pos[i][2])]]); continue
        v = []
        for n in range(0, 32, 2):
            if (*lab_of[i], n) not in taken:
                S[(i, n)] = new(); v.append(S[(i, n)])
        cl.append(v); amo(v)
    at = collections.defaultdict(list)
    for (i, n), x in S.items():
        at[(*lab_of[i], n)].append(x)
    for v in at.values():
        amo(v)
    sinks = collections.defaultdict(list)
    for e in les:
        for net in dict.fromkeys(e["lut"]["ins"]):
            sinks[net].append(e["id"])
    own = collections.defaultdict(dict)           # resource -> net -> var
    def res(k, v):
        if v not in own[k]:
            own[k][v] = new()
        return own[k][v]
    if EXT:
        for p_, r_ in IOALL["routes"].items():
            x_, y_, _n = IOALL["inputs"][p_]
            for j in r_["lines"]:
                cl.append([res(((x_, y_), "line", j), ("pin", p_))])
    node = lambda h: f"{h[0]}_X{h[1]}_Y{h[2]}_N0_I{h[3]}"
    SRC = collections.defaultdict(list)           # (LAB, line, net) -> [(var, hops of this source)]
    for net, rd in sinks.items():
        if net not in drv or net in EXT:
            continue
        d, kind = drv[net]; sl = lab_of[d]; sx, sy = sl
        ms = [n for n in range(0, 32, 2) if (d, n) in S]
        for m in ms:
            for b in (m, m + 1):
                B = res((sl, "buf", b), net); cl.append([-B, S[(d, m)]])
                src = f"FF_X{sx}_Y{sy}_N{m+1}" if kind == "reg" else f"LCCOMB_X{sx}_Y{sy}_N{m}"
                bn = f"LE_BUFFER_X{sx}_Y{sy}_N0_I{b}"
                for t in {lab_of[i] for i in rd}:
                    rel = "" if t == sl else f"@{sx-t[0]},{sy-t[1]}"
                    if not (HORIZ and rel and sy == t[1]) and not (PROVEN and rel and t[0] != 38):
                        for j in range(38):
                            if f"{j}|LE_BUFFER{rel}_I{b}" in LIS:
                                x = new(); cl.append([-x, B])
                                SRC[(t, j, net)].append((x, [(src, bn), (bn, f"LOCAL_INTERCONNECT_X{t[0]}_Y{t[1]}_N0_I{j}")]))
                    for rt in CHAINS.get((sx, sy, b), []):
                        if (rt[-1][1], rt[-1][2]) != t:
                            continue
                        x = new(); cl.append([-x, B])
                        cl.extend([-x, res(("wire", tuple(w)), net)] for w in rt[1:-1])
                        SRC[(t, rt[-1][3], net)].append((x, [(src, node(rt[0]))] + [(node(a_), node(b_)) for a_, b_ in zip(rt, rt[1:])]))
            res((sl, "ll", m), net); cl.append([-own[(sl, "ll", m)][net], S[(d, m)]])
    for (t, j, net), v in SRC.items():
        cl.append([-res((t, "line", j), net)] + [x for x, _ in v])
    P, USE = {}, []
    for e in les:
        i = e["id"]; t = lab_of[i]; uniq = list(dict.fromkeys(e["lut"]["ins"]))
        if only is not None and t not in only:
            continue
        pset = ["dataa", "datab"] if e["lut"].get("arith") else PORTS
        ns = [n for n in range(0, 32, 2) if (i, n) in S]
        for net in uniq:
            pv = {q: new() for q in pset}; P[(i, net)] = pv
            cl.append(list(pv.values())); amo(list(pv.values()))
            alt = []
            if net in EXT:
                pin, slot, pport, lines = EXT[net]
                if (*t, ns[0]) == tuple(slot) and len(ns) == 1 and pport in pv:
                    cl.append([pv[pport]]); USE.append((None, i, net, None)); continue
                return None
            if net not in drv:
                return None
            d, kind = drv[net]
            if d == i and kind == "reg" and "datac" in pv:
                x = new(); alt.append(x); cl.append([-x, pv["datac"]]); USE.append((x, i, net, "own"))
                cl.extend([-x, -S[(i, n)]] for n in ns if f"FF_N{n+1}" not in LIM.get(f"N{n}.datac", {}).get("codes", {}))
            if lab_of[d] == t:
                for m in [m_ for m_ in range(0, 32, 2) if (d, m_) in S]:
                    x = new(); alt.append(x); cl.append([-x, res((t, "ll", m), net)]); USE.append((x, i, net, ("ll", m)))
                    for n in ns:
                        for q in pset:
                            if f"LOCAL_LINE_I{m//2}_N0" not in LIM.get(f"N{n}.{q}", {}).get("codes", {}):
                                cl.append([-x, -S[(i, n)], -pv[q]])
            for j in range(38):
                if (t, j, net) in SRC:
                    x = new(); alt.append(x); cl.append([-x, res((t, "line", j), net)]); USE.append((x, i, net, ("line", j)))
                    for n in ns:
                        for q in pset:
                            if f"LOCAL_INTERCONNECT_I{j}" not in LIM.get(f"N{n}.{q}", {}).get("codes", {}):
                                cl.append([-x, -S[(i, n)], -pv[q]])
            cl.append(alt)
        for q in pset:
            amo([P[(i, net)][q] for net in uniq])
    for k, v in own.items():
        amo(list(v.values()))
    with tempfile.NamedTemporaryFile("w", suffix=".cnf") as f:
        f.write(f"p cnf {nv[0]} {len(cl)}\n" + "".join(" ".join(map(str, c)) + " 0\n" for c in cl)); f.flush()
        try:
            out = subprocess.run([YSAT, "--model", f.name], capture_output=True, text=True, timeout=tmo).stdout
        except subprocess.TimeoutExpired:
            print("pnr: SAT time-out", nv[0], "vars", len(cl), "clauses", flush=True); return None
    if not out.startswith("sat"):
        return None
    T = {int(t) for t in out.split() if re.fullmatch(r"\d+", t)} - {0}
    npos = dict(pos)
    for (i, n), x in S.items():
        if x in T:
            npos[i] = (*lab_of[i], n)
    pm, hops = {e["id"]: {} for e in les}, []
    for (i, net), pv in P.items():
        pm[i][net] = next(q for q, x in pv.items() if x in T)
    done = set()
    for x, i, net, how in USE:
        if x is None or x not in T or (i, net) in done:
            continue
        done.add((i, net)); X, Y, n = npos[i]; dst = f"LCCOMB_X{X}_Y{Y}_N{n}.{pm[i][net]}"
        d, kind = drv[net]; sx, sy, m = npos[d]; src = f"FF_X{sx}_Y{sy}_N{m+1}" if kind == "reg" else f"LCCOMB_X{sx}_Y{sy}_N{m}"
        if how == "own":
            hops.append((src, dst))
        elif how[0] == "ll":
            hops += [(src, f"LOCAL_LINE_X{X}_Y{Y}_N0_I{m//2}"), (f"LOCAL_LINE_X{X}_Y{Y}_N0_I{m//2}", dst)]
        else:
            hops += next(h for y, h in SRC[((X, Y), how[1], net)] if y in T) + [(f"LOCAL_INTERCONNECT_X{X}_Y{Y}_N0_I{how[1]}", dst)]
    return npos, pm, sorted(set(hops))


YSAT = os.path.expanduser("~/tools/oss-cad-suite-20261104/oss-cad-suite/bin/yices-sat")


def route(les, pos):
    """Per LAB: give every LUT input a path with decoded codes. Returns (port maps, hops, problems)."""
    drv = drivers(les)
    hops = []
    portmap = {}
    problems = []
    lab_les = collections.defaultdict(list)
    for e in les:
        lab_les[pos[e["id"]][:2]].append(e)
    # shared resources (by LAB): local line of LE n -> net; buffer b -> net; interconnect line j -> net
    ll, buf, line = {}, {}, {}

    def options(lab, n, port, net):
        """paths (label, resources needed) from net to LE n's port in lab"""
        out = []
        if net in EXT:
            pin, slot, pport, lines = EXT[net]
            if (lab[0], lab[1], n) == tuple(slot) and port == pport:
                out.append(("pin", [((lab, "line", j), ("pin", pin)) for j in lines], []))
            return out
        if net not in drv:
            return out
        i, kind = drv[net]
        sx, sy, m = pos[i]
        x, y = lab
        codes = LIM.get(f"N{n}.{port}", {}).get("codes", {})
        if (sx, sy) == lab and m == n and kind == "reg" and port == "datac" and f"FF_N{n+1}" in codes:
            out.append(("own", [], [(f"FF_X{x}_Y{y}_N{n+1}", f"LCCOMB_X{x}_Y{y}_N{n}.datac")]))
        src = (f"FF_X{sx}_Y{sy}_N{m+1}" if kind == "reg" else f"LCCOMB_X{sx}_Y{sy}_N{m}")
        if (sx, sy) == lab and f"LOCAL_LINE_I{m//2}_N0" in codes:
            k = (lab, "ll", m)
            out.append(("ll", [(k, (net, kind))], [(src, f"LOCAL_LINE_X{x}_Y{y}_N0_I{m//2}"),
                                                   (f"LOCAL_LINE_X{x}_Y{y}_N0_I{m//2}", f"LCCOMB_X{x}_Y{y}_N{n}.{port}")]))
        rel = "" if (sx, sy) == lab else f"@{sx-x},{sy-y}"
        for b in (m, m + 1):
            for j in range(38):
                if HORIZ and rel and sy == y:
                    continue                 # horizontal source: measured table (CHAINS) only
                if PROVEN and rel and x != 38:
                    continue                 # vertical direct links are board-proven in column 38 only
                if f"{j}|LE_BUFFER{rel}_I{b}" in LIS and f"LOCAL_INTERCONNECT_I{j}" in codes:
                    res = [((sx, sy, "buf", b), (net, kind)), ((lab, "line", j), net)]
                    out.append(("buf", res, [(src, f"LE_BUFFER_X{sx}_Y{sy}_N0_I{b}"),
                                             (f"LE_BUFFER_X{sx}_Y{sy}_N0_I{b}", f"LOCAL_INTERCONNECT_X{x}_Y{y}_N0_I{j}"),
                                             (f"LOCAL_INTERCONNECT_X{x}_Y{y}_N0_I{j}", f"LCCOMB_X{x}_Y{y}_N{n}.{port}")]))
        node = lambda h: f"{h[0]}_X{h[1]}_Y{h[2]}_N0_I{h[3]}"
        for b in (m, m + 1):
            for rt in CHAINS.get((sx, sy, b), []):
                j = rt[-1][3]
                if (rt[-1][1], rt[-1][2]) != lab or f"LOCAL_INTERCONNECT_I{j}" not in codes:
                    continue
                res = [((sx, sy, "buf", b), (net, kind))] + [(("wire", tuple(w)), net) for w in rt[1:-1]] + [((lab, "line", j), net)]
                hp = [(src, node(rt[0]))] + [(node(a_), node(b_)) for a_, b_ in zip(rt, rt[1:])] + [(node(rt[-1]), f"LCCOMB_X{x}_Y{y}_N{n}.{port}")]
                out.append(("wire", res, hp))
        return out

    owner = {}                                   # resource -> value
    if EXT:                                      # bundle in use: every bundled pin's local line is taken
        for p_, r_ in IOALL["routes"].items():
            x_, y_, _n = IOALL["inputs"][p_]
            for j in r_["lines"]:
                owner[((x_, y_), "line", j)] = ("pin", p_)

    def fits(res):
        return all(owner.get(k, v) == v for k, v in res)

    if os.environ.get("PNR_SAT"):                # 6t: all LABs at once with a SAT solver instead of the backtracking below
        res, bad = route_sat(lab_les, pos, options, owner)
        if res is None:
            return portmap, [], [f"SAT: LABs without a complete routing: {bad}"]
        for eid, net, port, o in res:
            portmap.setdefault(eid, {})[net] = port
            hops.extend(o[2])
        for e in les:
            portmap.setdefault(e["id"], {})
        return portmap, sorted(set(hops)), []

    # the LE local line: also its own output select (comb or reg) -> stored as ("ll", m) owner
    for lab, group in lab_les.items():
        # order LEs by fewest free choices: route hard ones first
        work = []
        for e in group:
            n = pos[e["id"]][2]
            ins = [net for net in e["lut"]["ins"]]
            work.append((e, n, ins))
        budget = [int(os.environ.get("PNR_SOLVE_BUDGET", "200000"))]
        def solve(idx, acc):
            if idx == len(work):
                return acc
            budget[0] -= 1
            if budget[0] < 0:                      # backtracking budget: give up on this placement
                return None
            e, n, ins = work[idx]
            uniq = list(dict.fromkeys(ins))
            ar_ = e["lut"].get("arith")
            # arithmetic LEs: operands on dataa/datab only. datac on a chain's first LE (e.g. its own FF fed back on
            # datac) gives a mask Quartus rejects (Error 14038) and failed on the board (lfsr2c, chD, 2026-11-30);
            # PNR_ARITH_DATAC=1 restores the old behaviour.
            pset = (["datad", "datac"] if e["lut"].get("ft") else PORTS) if not ar_ else (["dataa", "datab", "datac"] if ar_["i"] == 0 and os.environ.get("PNR_ARITH_DATAC") else ["dataa", "datab"])
            if lab[1] <= int(os.environ.get("PNR_CDROWS", "21")) and not ar_:     # 6r: Quartus-style ports (datac/datad first) in LABs of rows <= 21 (PNR_CDROWS=0: off); dataa/datab there FAIL on the board with the full row-21 clock tree
                pset = sorted(pset, key=lambda p_: {"datac": 0, "datad": 1}.get(p_, 2))
            for perm in itertools.permutations(pset, len(uniq)):
                plan, added = [], []
                ok = True
                for net, port in zip(uniq, perm):
                    opts = options(lab, n, port, net)
                    opts.sort(key=lambda o: ({"pin": 0, "own": 0, "ll": 1, "buf": 2, "wire": 3}[o[0]], sum(1 for k, v in o[1] if k not in owner)))
                    chosen = None
                    for o in opts:
                        if fits(o[1]):
                            chosen = o
                            break
                    if chosen is None:
                        ok = False
                        break
                    for k, v in chosen[1]:
                        if k not in owner:
                            owner[k] = v
                            added.append(k)
                    plan.append((net, port, chosen))
                if ok:
                    r = solve(idx + 1, acc + [(e, n, plan)])
                    if r is not None:
                        return r
                for k in added:
                    owner.pop(k, None)
            return None
        work.sort(key=lambda w: -len(set(w[2])))
        res = solve(0, [])
        if res is None:
            alone = []
            for e, n, ins in work:
                if not any(all(options(lab, n, p_, net) for net, p_ in zip(list(dict.fromkeys(ins)), perm))
                           for perm in itertools.permutations(PORTS, len(set(ins)))):
                    alone.append((n, [(net, drv.get(net, ('?',))[1] if net in drv else 'const', pos[drv[net][0]] if net in drv else None) for net in dict.fromkeys(ins)]))
            problems.append(f"LAB {lab}: no complete routing; LEs unroutable even alone: {alone[:3]}")
            continue
        for e, n, plan in res:
            portmap[e["id"]] = {net: port for net, port, _ in plan}
            for net, port, o in plan:
                hops.extend(o[2])
    return portmap, sorted(set(hops)), problems


def mask_for(lut, pm):
    """16-bit lut_mask with the logical inputs on the chosen ports; unused ports don't matter."""
    if lut.get("arith"):
        return arith_mask(lut, pm)
    idx = {p: i for i, p in enumerate(PORTS)}
    m = 0
    for k in range(16):
        li = 0
        for j, net in enumerate(lut["ins"]):
            li |= ((k >> idx[pm[net]]) & 1) << j
        m |= lut["init"][li] << k
    return m


# ---------------------------------------------------------------- write design directory
def write(name, les, pos, pm, hops, clk_net):
    d = f"{R}/work/{name}"
    os.makedirs(d + "/simulation/modelsim", exist_ok=True)
    q = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_A15 -to led"]
    vo, pips = [], list(hops)
    labs_ff = set()
    for e in les:
        x, y, n = pos[e["id"]]
        ln = f"le{e['id']}"
        q.append(f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to {ln}")
        vo.append(f"defparam \\{ln} .lut_mask = 16'h{mask_for(e['lut'], pm[e['id']]):04X};")
        if e["ff"]:
            q.append(f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to r{e['id']}")
            pips += [(f"LCCOMB_X{x}_Y{y}_N{n}", f"FF_X{x}_Y{y}_N{n+1}.d"),
                     (f"BLK_CLK_BUF_X{x}_Y{y}_N0_I{CLKLINE.get((x, y), 5)}", f"FF_X{x}_Y{y}_N{n+1}.clk")]
            labs_ff.add((x, y))
    for (x, y) in labs_ff:
        i_ = CLKLINE.get((x, y), 5)
        pips.append((f"LAB_CLK_X{x}_Y{y}_N0_I{i_}", f"BLK_CLK_BUF_X{x}_Y{y}_N0_I{i_}"))
    open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")
    open(d + "/simulation/modelsim/top.vo", "w").write("\n".join(vo) + "\n")
    json.dump(sorted(set(map(tuple, pips))), open(d + "/pips.json", "w"))
    # the generator scores against work/<name>/top.rbf: give it the empty-device vote (score only)
    E = [open(f"{R}/work/bl_e{i}/top.rbf", "rb").read() for i in (1, 2, 3)]
    base = Rbf(bytes((a & b) | (a & c) | (b & c) for a, b, c in zip(*E)))
    base.fix_crcs()
    base.save(d + "/top.rbf")
    return d


RESULT = None
SYNTH_JSON = None
USER_PLACED = {}


def user_places(dffs):
    """--place file: 'reg[bit] x,y,n' fixes the LE whose register holds reg[bit] (a chain follows its member)"""
    if "--place" not in sys.argv:
        return {}
    netnames = json.load(open(SYNTH_JSON))["modules"]["top"]["netnames"]
    out = {}
    for l in open(sys.argv[sys.argv.index("--place") + 1]):
        l = l.split("#")[0].split()
        if len(l) != 2:
            continue
        m = re.match(r"(\w+)(?:\[(\d+)\])?$", l[0])
        net = netnames[m[1]]["bits"][int(m[2] or 0)]
        f = [f for f in dffs if f["q"] == net or f["q"] == f"{f['name']}_qn" and net == f.get("q_orig")]
        if not f:
            sys.exit(f"pnr: --place: no register for {l[0]}")
        out[f[0]["name"]] = tuple(map(int, l[1].split(",")))
    return out


def try_place_route(les, labs, fixed_names, seed, attempts=int(os.environ.get("PNR_ATTEMPTS", "25"))):
    global RESULT
    for attempt in range(attempts):
        pos, c = place(les, labs, fixed_names, seed + attempt)
        if pos is None:
            return False
        if FT:
            if LASTBAD[0]:
                if os.environ.get("PNR_VERBOSE"):
                    print(f"pnr: seed {seed + attempt}: placement cost {c}, {LASTBAD[0]} unresolved")
                continue
            fixed_ids = {e["id"] for e in les if e["lut"]["name"] in fixed_names or (e["ff"] and e["ff"]["name"] in fixed_names)}
            r_ = insert_feedthroughs(les, pos, labs, fixed_ids)
            if r_ is None:                         # exact slots taken: relaxed insertion + in-LAB re-placement
                RELAX[0] = True
                r_ = insert_feedthroughs(les, pos, labs, fixed_ids)
                RELAX[0] = False
                if r_ is not None:
                    pos3, c3 = place(r_[0], labs, fixed_names, seed + attempt, init=r_[1], noft=True)
                    print(f"pnr: seed {seed + attempt}: relaxed feed-through insertion, pass 2 cost {c3}, {LASTBAD[0]} unresolved")
                    if pos3 is None or LASTBAD[0]:
                        r_ = None
                    else:
                        for f_ in r_[2]:
                            f_["slot"] = list(pos3[f_["id"]])
                            f_["src"] = list(pos3[[e["id"] for e in r_[0] if str(e["lut"]["out"]) == f_["net"] or (e["ff"] and str(e["ff"]["q"]) == f_["net"])][0]])
                        r_ = (r_[0], pos3, r_[2])
            if r_ is None:
                print(f"pnr: seed {seed + attempt}: placement cost {c}, feed-through insertion failed")
                continue
            les2, pos2, fts = r_
            pm, hops, probs = route(les2, pos2)
            if not probs:
                RESULT = (pos2, c, pm, hops, les2)
                FTS[:] = fts
                return True
            print(f"pnr: seed {seed + attempt}: placement cost {c}, {len(fts)} feed-throughs, routing failed: {probs[0][:200]}")
            continue
        if os.environ.get("PNR_SATPLACE"):
            r_ = sat_place_route(les, pos, fixed_names, float(os.environ.get("PNR_SATTMO", "120"))) if not LASTBAD[0] else None
            print(f"pnr: seed {seed + attempt}: placement cost {c}, {LASTBAD[0]} violations", "" if LASTBAD[0] else "SAT " + ("ok" if r_ else "no"), flush=True)
            if not r_ and not LASTBAD[0] and os.environ.get("PNR_REPAIR"):
                r_ = sat_repair(les, pos, labs, fixed_names, float(os.environ["PNR_REPAIR"]), random.Random(seed + attempt))
            if not r_ and not LASTBAD[0]:
                bad = [l for l in labs if not sat_place_route(les, pos, fixed_names, 20, {tuple(l)})]
                inn = collections.Counter(t for _, _, _, t in crossings(les, pos)); n_ = collections.Counter(tuple(p_[:2]) for p_ in pos.values())
                print("pnr:   LAB: LEs/foreign nets", " ".join(f"{l[0]},{l[1]}:{n_[tuple(l)]}/{inn[tuple(l)]}{'*' if l in bad else ''}" for l in labs), "(* = fails alone)", flush=True)
            if r_:
                RESULT = (r_[0], c, r_[1], r_[2], les)
                return True
            continue
        # 6t: PNR_BADCHK: judge by real violations; legal hops cost 20 each, so a design with 15 or more exceeds the cost limit
        if LASTBAD[0] if os.environ.get("PNR_BADCHK") else c >= int(os.environ.get("PNR_MAXCOST") or (300 if os.environ.get("PNR_CHAIN_SHUFFLE") else 500)):   # 6o: PNR_MAXCOST for long ladders (28 vertical links x 10 + chain 20 = 300 is not a violation)   # 300: hop source at the wrong LE; 500: vertical link from the wrong LE; 1000: no decoded path
            if os.environ.get("PNR_VERBOSE"):
                print(f"pnr: seed {seed + attempt}: placement cost {c}, {LASTBAD[0]} violations", flush=True)
            continue
        pm, hops, probs = route(les, pos)
        if not probs:
            RESULT = (pos, c, pm, hops, les)
            return True
        print(f"pnr: seed {seed + attempt}: placement cost {c}, routing failed: {probs[0][:200]}")
    return False


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    vfile, name = args[0], args[1]
    labs = [(38, 30), (38, 31), (38, 32)]
    if "--labs" in sys.argv:
        labs = [tuple(map(int, s.split(","))) for s in sys.argv[sys.argv.index("--labs") + 1].split(":")]
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 1
    os.makedirs(f"{R}/work/pnr", exist_ok=True)
    shutil.rmtree(f"{R}/work/{name}", ignore_errors=True)          # no stale results from an older run
    if "--bundle" in sys.argv:
        load_bundle(sys.argv[sys.argv.index("--bundle") + 1])
    pins = read_pins(sys.argv[sys.argv.index("--pins") + 1]) if "--pins" in sys.argv else {("clk", 0): "R8", ("led", 0): "A15"}
    for absorb in (True, False):     # outputs driven by a register: place it at the slot; else insert one
        global SYNTH_JSON
        SYNTH_JSON = f"{R}/work/pnr/{name}.json"
        ports, luts, dffs = synth(vfile, SYNTH_JSON)
        ADD_IO_ABSORBED.clear(); EXT.clear(); INV_OUT.clear(); INVERTED_PINS.clear()
        INV_OUT.update(push_back(ports, luts, dffs))
        up = user_places(dffs)                     # user placement first: such a register is never absorbed
        USER_PLACED.clear(); USER_PLACED.update(up)
        fixed_names, ext, outs = add_io(ports, luts, dffs, pins, absorb)
        fixed_names.update(up)
        EXT.update(ext)
        les = pack(ports, luts, dffs)
        if try_place_route(les, labs, fixed_names, seed):
            break
        print(f"pnr: no routable placement with absorb={absorb}")
    else:
        sys.exit("pnr: no routable placement found")
    pos, c, pm, hops, les = RESULT
    clk_net = ports["clk"][1][0]
    print(f"pnr: {len(luts)} LUTs, {len(dffs)} DFFs -> {len(les)} LEs" + (f" ({len(FTS)} feed-through)" if FT else ""))
    for f_ in FTS:
        print(f"pnr: feed-through le{f_['id']} at {tuple(f_['slot'])} ({f_['kind']}): net {f_['net']} from {tuple(f_['src'])} -> LAB {tuple(f_['dst_lab'])}")
    print(f"pnr: placed (cost {c}), routed {len(hops)} hops, LABs {sorted({p[:2] for p in pos.values()})}")
    d = write(name, les, pos, pm, hops, clk_net)
    json.dump({"pins": {f"{k[0]}[{k[1]}]": v for k, v in pins.items()}, "outputs": outs, "absorbed": ADD_IO_ABSORBED,
               "inverted_pins": sorted(INVERTED_PINS), "bundle": BUNDLE,
               "chains": [[e["id"] for e in sorted((e for e in les if e["lut"].get("arith") and e["lut"]["arith"]["chain"] == cn), key=lambda e: e["lut"]["arith"]["i"])]
                          for cn in sorted({e["lut"]["arith"]["chain"] for e in les if e["lut"].get("arith")})],
               "inputs": sorted({v[0] for v in ext.values()}),
               "placement": {str(k): v for k, v in pos.items()}, "les": [{"id": e["id"], "lut": e["lut"]["name"], "ff": e["ff"]["name"] if e["ff"] else None, **({"ft": True} if e["lut"].get("ft") else {})} for e in les],
               **({"feedthroughs": FTS} if FT else {})},
              open(d + "/pnr.json", "w"), indent=0)
    print(f"pnr: design directory {d}")


if __name__ == "__main__":
    main()
