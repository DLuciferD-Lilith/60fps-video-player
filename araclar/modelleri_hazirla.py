# SPDX-License-Identifier: GPL-3.0-only  (vs-mlrt yöntemine dayanır; dağıtılan programa girmez)
"""RIFE ONNX dosyalarını bir kez hazırlar -> modeller/ (yalnızca geliştirmede; torch ve onnx gerekir).

Uygulama bu dosyalardan TensorRT motorunu kullanıcının bilgisayarında derler; çalışırken torch gerekmez.
  rife46_s{ölçek}.onnx  : vs-mlrt'nin RIFE 4.6'sı, hareket hesabı ölçeği gömülü, float16
  rife425_s{ölçek}.onnx : RIFE 4.25, Head hariç; girdiler img0, img1, f0, f1, timestep, flow_div, grid
  head425.onnx          : RIFE 4.25 Head (her kaynak karede bir kez: [1,3,h,w] -> [1,4,h,w])
"""
import sys
import warnings
from pathlib import Path

import onnx
import torch
import torch.nn as nn
from onnx.numpy_helper import from_array, to_array
from onnxconverter_common import float16

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "araclar"))
VS_MLRT = ROOT / "runtime" / "vs" / "Lib" / "site-packages" / "vapoursynth" / "plugins" / "models" / "rife"
HEDEF = ROOT / "modeller"
OLCEKLER = (0.5, 1.0)


def _olcek_uygula(m, olcek):
    """Hareket (optical flow) hesabını küçük çözünürlükte yaptır; çıkış yine tam boyut.

    vs-mlrt'nin yöntemi (RIFE <= 4.6): modelin içindeki yeniden boyutlandırma ve akış çarpanı
    sabitlerini ölçeğe göre değiştirir. Hesap yükü kabaca ölçeğin karesiyle azalır.
    """
    sayac = 0
    for d in m.graph.node:
        if len(d.output) == 1 and d.op_type == "Constant" and d.output[0].startswith("onnx::Resize"):
            sayac += 1
            a = to_array(d.attribute[0].t).copy()
            a[2:4] = a[2:4] / olcek if sayac % 3 == 2 else a[2:4] * olcek
            d.attribute[0].t.raw_data = from_array(a).raw_data
    carpan = 0
    for d in m.graph.node:
        if len(d.output) == 1 and d.op_type == "Constant" and d.output[0].startswith("onnx::Mul"):
            carpan += 1
            a = to_array(d.attribute[0].t).copy()
            a = a / olcek if carpan % 2 == 1 else a * olcek
            d.attribute[0].t.raw_data = from_array(a).raw_data
    if (sayac, carpan) != (11, 7):
        raise ValueError("Bu model ölçek ayarını desteklemiyor (yalnızca RIFE 4.0-4.6)")


def rife46():
    for olcek in OLCEKLER:
        m = onnx.load_from_string((VS_MLRT / "rife_v4.6.onnx").read_bytes())
        if olcek != 1.0:
            _olcek_uygula(m, olcek)
        m = float16.convert_float_to_float16(m, keep_io_types=False, disable_shape_infer=True)
        (HEDEF / f"rife46_s{olcek:g}.onnx").write_bytes(m.SerializeToString())


class _Sarmal(nn.Module):
    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, img0, img1, f0, f1, timestep, flow_div, grid):
        return self.net(img0, img1, timestep, flow_div, grid, f0, f1)


def _disa_aktar(model, girdiler, adlar, cikis, eksenler, yol):
    # torch.onnx Türkçe karakterli yola yazamayabilir: bellekte üretilir, Python ile yazılır
    import io
    tampon = io.BytesIO()
    with torch.inference_mode(), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        torch.onnx.export(model, girdiler, tampon, input_names=adlar, output_names=[cikis], opset_version=19,
                          dynamo=False, dynamic_axes=eksenler)
    yol.write_bytes(tampon.getvalue())


def rife425():
    from rife425_kaynak.IFNet_HDv3_v4_25 import Head, IFNet
    sd = torch.load(ROOT / "araclar" / "rife425_kaynak" / "flownet_v4.25.pkl", map_location="cpu")
    sd = {k.replace("module.", ""): v for k, v in sd.items() if "module." in k}
    dev, dt = torch.device("cuda"), torch.float16
    ph, pw = 256, 256
    adlar = ["img0", "img1", "f0", "f1", "timestep", "flow_div", "grid"]
    for olcek in OLCEKLER:
        net = IFNet(olcek, False)
        net.load_state_dict(sd, strict=False)
        net.eval().to(dev, dt)
        ins = (torch.rand(1, 3, ph, pw, device=dev, dtype=dt), torch.rand(1, 3, ph, pw, device=dev, dtype=dt),
               torch.rand(1, 4, ph, pw, device=dev, dtype=dt), torch.rand(1, 4, ph, pw, device=dev, dtype=dt),
               torch.full((1, 1, ph, pw), 0.5, device=dev, dtype=dt),
               torch.ones(2, device=dev, dtype=torch.float), torch.zeros(1, 2, ph, pw, device=dev, dtype=torch.float))
        eksenler = {ad: {2: "h", 3: "w"} for ad in adlar if ad != "flow_div"}
        eksenler["out"] = {2: "h", 3: "w"}
        _disa_aktar(_Sarmal(net).eval(), ins, adlar, "out", eksenler, HEDEF / f"rife425_s{olcek:g}.onnx")

    head = Head()
    head.load_state_dict({k.replace("encode.", ""): v for k, v in sd.items() if "encode." in k})
    head.eval().to(dev, dt)
    _disa_aktar(head, (torch.rand(1, 3, ph, pw, device=dev, dtype=dt),), ["img"], "feat",
                {"img": {2: "h", 3: "w"}, "feat": {2: "h", 3: "w"}}, HEDEF / "head425.onnx")


if __name__ == "__main__":
    HEDEF.mkdir(exist_ok=True)
    rife46()
    rife425()
    for f in sorted(HEDEF.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e6:.1f} MB")
