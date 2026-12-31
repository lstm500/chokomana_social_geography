"""ちょこまな・しゃかい（ちり）の Streamlit アプリ。"""
# 2026-12-22：このファイルの教材づくり（下の全部）は、サーバーの起動中に1回だけ行う。
# Streamlit は記録の保存などのたびに app.py を最初から実行し直すので、毎回組み立てると0.1秒前後ずつ余分にかかる。
# app.py を差し替えたら（更新日時・サイズが変わったら）組み立て直す。画面を出す処理 main() は毎回実行する。
def _cm_run_main_only():
    import importlib.util
    import sys
    from pathlib import Path

    import streamlit as st

    @st.cache_resource(max_entries=1, show_spinner=False)
    def load(stamp):
        spec = importlib.util.spec_from_file_location('cm_app_main', __file__)
        module = importlib.util.module_from_spec(spec)
        sys.modules['cm_app_main'] = module
        spec.loader.exec_module(module)
        return module

    info = Path(__file__).stat()
    load((info.st_mtime_ns, info.st_size)).main()
    st.stop()


if __name__ == '__main__':
    import sys as _cm_sys
    import streamlit.runtime as _cm_runtime
    if len(_cm_sys.argv) < 2 and _cm_runtime.exists():
        _cm_run_main_only()

from base64 import b64decode
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
from time import perf_counter
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from uuid import UUID, uuid5
from zlib import decompress

import streamlit as st
from streamlit.components.v1 import declare_component

# SVG輪郭（国土地理院「地球地図日本」由来）。詳しい出典はREADME.mdを参照。
MAP_DATA = (
    "eNqEve3Obkt2FXYv/Xtrq74/uIbuG2iUH05AgR8xEUl+RZFy2h2M7bbNlwMhdjoGDAYc4zZyiEwMF7N92u67yFNjjDlrrufd"
    "rUhHW+PUW6ueWrWq5vec9Vf/x+/8zb/2nb/ynZS/8+k7v/gL/81ff+Fvf/SPf/on/+Fn3/zDV9Pf/uu/8Nf+5i/+16/WL9/8"
    "xy/f/PMv3/zal29++OWbf/3lm7/z+vMv/OJ/9Tf+1t/+zl/5q633z3l+yql8HuO/+PSd//Jv/Q+/+Nf+u9cfat+f9/xU2+dc"
    "PpXXn9en/PqfVF+d/ttf+O//xmvk77Vymlv/3L57YP/U2ucBOD61itb6eX5q5XN+wdfDn1r+3K01fd7WanB/qvvzfMH+an1B"
    "PtY+1SX4mtDACP3AiZ8AXJ8T4DqtZ4TBx8oLzjMYR5hsTYD99D3zfXU7cANuwZpeb/GCr741nw7jjEDY1TrO+swLXzOr9fxa"
    "Q996fqKdSb7gOo+dDv1z1Vu8/k2azutl61mHF3yt52slx5lZe83kU1tnOq9/X2uGJXnBcWAFXAeuF9yv1p7OG5+GTx1L/fo3"
    "ferl9H39bR3I1vyp1/NrBl9v8fpb+9TbGezV8GodZ7DztwNf0zl75VNfgOM1344f7md9Rzqv2c+ivmAH3J9GPvMdZyVHPYOd"
    "hk+jnR8eZ8MMLMnrb6++40xynM/9hK9fe3Urn8bECOcLDbz8+ffTxJrNM/WJN37B/Wliy82zER2i9fWas53H6hl3rgOxf1c7"
    "fbF31nwt1MRr7rPB5z7j7vM1X/DVd59NO/Hyu7/GXVj1/Zqqwcm+G3Cd1gU4P62Mcc/qvOC0DvhC+3zjF9yA/dOqaN2vX3vB"
    "ZfBsrv46kS94pt7TOvCsWc/pPHa+W8/njV8d1gs29s2A7YzweiwPjtsBMYfz2PmamE7PGDej7zqPZbUCZsBpEDNLp0M5n/v1"
    "8uMFzyTPIr8g1ux8wl7ONsKq99cxfS1UQ+uZw8R0XmczX9j53Q7EJzyP4bsV/MSZzjw7quPwzrN/BTvGRYeOEQCxUBxsAnb7"
    "xge28xYDsPILnbeYZ81Oaz6t87zxC776LsFy4AZ8rcPGJNPpu9F6PsvOWpL5aeNblLMfXruGMyuf9tRbtAOnXvNsFeu7tFAO"
    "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"
    "dXKt6P7J6jMDTrJfVLk5iYfbFGqdbiupdUjymsA+jvpAggtFymu1GkgJOMumo30O20FlOALfq1bZgIr3GToXS+7Yc17M7Vqr"
    "+QY2zlRVkfJazVU8gYdcZbVmcYxtGFyior6C4eRcotakgvc8yyPgpuL0B2cVODeMb1GTivcnH7Opv7nDa1mS3EmL7BKAWoba"
    "X3MoXe0d9M2KplcVR4c2UIrGX6CT1cdM4k4L2LhQzVvjL+DkGobVdkrAPAsZ9Hl5nxH61zBmdRedtUctJ2o/S/Q/PbWlqEW9"
    "aVdX64raWNTSntrb7R+1vagFRu3QtcbIjfflxj/9P3/pp7/9+x+58e9/+eZ3v5q3ByWnYW1nfr85cw6qQsei9DlVeL/aw++F"
    "dUt2gQO7j6cG9tDMosYWNbmo4UXN76kRXk0xapBPzTJqnO+aaJH/ILkW26X9zLc989xLC3vsfX/Gffvcz3efP/d/PBfxvMRz"
    "dM9XPHfxPFbx7vl2fuO5juc90oEnfbh0I9KTQGci/XnQpSe9unQs0rdI9yI9jHQy0s8nXb30NtLhJ32+dDvS80jnI/1/8gXn"
    "F7i0qjJchto5+1A7f8NZNm791lj63Q3s8o/aIQMMrkmTVtS8nevQVCZ62rvggqxaTWPjOMs0+NpUAjo5Bg2p1Myg2XN9oAXW"
    "WlW2mpjaYQ+42ncZSd9uSsusvOAINXa1l2ghQJ0hw0slr2fAC7jb3Hhxh/ep9rvc53yXYuW1V8AbZ2SZJYOXdaAU9pGZp61P"
    "sXcfaOecKWOblnzaE7RqthfghXNaVWtYcjvfnWdclg9Y5VFDv+atPpT5re6w+NHI0guuBWXqXZLxi2G6Bi0o1DWyrb9wlhWz"
    "2/yzfescrDXRcnMtOtHSU3+OZShajKIlKVqYouUpWqSipSpasIJlK1q8HpawaCGLlrNoUYuWtiYLXMxTzyn4af7Tv/jZv/yD"
    "j/zu773Y3NedNOem4MV9NR/87mgxmvTRFT6PI41+Xg/dsyXR2Nc74vLMihpaRyItRp9RDl+0tA7R2AJcvb2HPl19zrOg7bwE"
    "DDWrKsNwK/c8eBMutzzz78ANe3t5O/YJb2cmr+H4qJcGqmV6aJ3iUw14YP9v4Aw8gHkuir1jwX7AJXjifbjkU+flBLxan8Yz"
    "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"
    "buwl3/PMUxNeijYujpfmsH3Nl+cT2ZhT4yw/X0lj1vBbCTj2GX7uLDo5Yf9nW9uRPeK8jHy/EYug6VlLie3eZ+p8WQptGTc5"
    "wPDAmEX0pHt/yBLDUmU55vL2okg7zmcq6u7iOzfDQzlf9i5dYzZFmZdhOV8NmNF70+fZNf87B4t0T0ZnEKFeRvModsPW3vzZ"
    "pnEOjer6rQ7c/b0sfXUAWzRhYbQocuWK8gqrniXdTt4HNHx0LxNRFFVfRGOzchsLo2k7aSZ5EPgLI2XJFxwP78/ftfTe5H2a"
    "xlzGd8a6vIOR0+RNov98dquExfI+VbyDcx4BF+/POfN8ZfVpxn8ZuY6i/IXF4xr3HnNI+X2tpEmxdaOswoKkregdm8rDlDGv"
    "XKQyUZCXVDCOZ8rKPlXgqeJxj3aVg5riszX02SoQXLyIMPsnU3QZLHpcr1G+3Y87aX/6z37/591J+29gjf0YFPp6bx2fZ1Do"
    "cYCxRE8/QZGf53HXf35cKFdZPKbJhcxiMF4alIV+alcxmOrtjInoKh6UrGyp4y1JkK5fFXSpVlTGy6Z5+/SCRFlFYhg/lSzD"
    "uJVbnMYLEvW3okXPYka3yFEsfhSLIsViSbGI0jMrulqmcsz2i1mAj+zAmDUYswmfWYaedfqIN37GIcf45Bi3fOOZY5xzFTdY"
    "b3HRMV46xlGH+OoYd/2I056SvLpiUhTjzVg55l8wJm6E0nwsqtFMCvNvDalN5fUYU1xD7gnLxjLumKVxGTfOkrOMI+a+Yhxx"
    "nSoisiyujfG/enbfsrQsRsJ4N8aw1HGL33DPO67evyrXYAA3yxeoRfHwVWEZiu2vRfNkuMkC7gpPOX0Yi7Qs5p8xSsNi3Nie"
    "vb15GIrWtoRYeuEs3KygCGPo+r5jMtesbJc+1J95YRy/Wzxdsv0pjO9ejMNsi8Xjlcxl3uzzsnSFygi4KkRGlQOKaYFVIRoq"
    "wlSz6MAKFLGE0s0/+63/8LNf/srFQcgT/OYPv0IOy+slWMivP4sbHuM/g0tzPuW1+jwx8v0RWcFyx4qRtHLW7S2OMsZXhrjL"
    "GI/5iNOM8ZsxrvMZ73njQGN8KPvs91LJsYTyo7RyLLm8Qp+pKwnmW7nmZxnnWN75ln2O5aCfZaJv+ehYVvpjuemu2NJtURyP"
    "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"
    "t7PPsgsf6JueLfRpqr/S3nBXVe9tl0swAm6O67PmpRmqS2aVv3mRRXdsNbgqLsToVh2cKfccfyX91kIBXF6SVFD0NtvFPKte"
    "X/aytW1WGLfDhr/sas6GIrnVasOsftd5saIw24d8/QvYLwpa9OPgbK6pGICBPn7h0ANP1TTjOH45k7dX4GaXGK2l60c7cAJu"
    "wBV7j5h+9jMf+oO62nlhUvVxwOLXupcqralYiBZw9XexPsXxCP05/6p3yeYD4roJd9W3WFjzZZc8rabxK7Bf/rTsyr8EzEuk"
    "hn3rBjaxsi6jysArtBcfM4XfSro6cGEvbXsX1sTib01732yXqHCcafEhxS5RaXZxSvdxuvoMu1CFl1SxfANjSGZXrY7sfXiZ"
    "TFccBS+f6fZ9563tofNIOsNzqvG5Vln1Er0mEC/PaUmX3jTzkbFWB/2erOdBesgzTho7Wftk3EtghLtidVZoX/bu9LH6s+2t"
    "fSiOgvTByjfUOUKfLjrP9fE4jdkv3VZ5CLZzTPCmuWRn2/at6bNTqQjirNIP3CcJz3L/eI0i1jajHW9V8cHs7danG0/3kiXZ"
    "zgV9dmvKlzdx1pbx5bXVfwPTzsmzRjtns7NGfxbrvhTStCnfk9ONPPVbw2zIK1RjUP9+z2mGGM/xacJiwfG0Lo1KS2fWKxgs"
    "85v4u6clWprMbLKKTATT1pPmI55Hmp6WmcuSrT/NVvxGuYjO0yafce5YH6g7bmqnTb4FXIzvZDuPCX63ahc90QfHC4vyEI9L"
    "toaT1TCGztFEu19klO0Cq2x+PdYvzVan9LZDhtGz6drtWV80Wz3S8uY3jP7Ep5/R/Y/RL/nwV0Y/ZvRvRr9n9IdGP2n0n0a/"
    "avS3Rj/s0z8b/bbRn3v9vB/9v1l9rr84+pGjfzn6nb/mj84f/NfRr3393U8/+PWPR7+5+9Oj+hAvWvnh//4XP/69j+rDD5BC"
    "9Ltfq9byIrqk4as/q7V02OXPYh3T9Ym3PM6nh/W9ajnHm5XoaT26VqVobYpWqGidelqtojUrWrmi9WsHy9m1lkUrWrSuRatb"
    "tMbZ3XLbMtG5hR8Wvmj5ixbBaCmMFsRoWYwWx6cl8looo+UyWjSfls6t+cMJY3P7iqvcno2u9evGj6746KKPrvvo0o+u/hgC"
    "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"
    "/NmkTTMtZQabSc+WfVOiiqUxLttkjoulKbFeGU143GQ0QVZLAyx6F2tnCtKg+t2CtGLFzoppCZQ+VJRwXHukJCOTpKZpBm/9"
    "d2hfFtawLCQi+W91/a6HQZz5vCZX6hWfxAqnyJSLW2K7U6y52EC8oYI/zBsqOKESXlLsm2M2iWQr9OnOvjkhGiWWBXtMlylH"
    "kCnHo725vGvtZ9l5N4bPwmpWioBRCC3di8FY//GsgRVvGv29v/uXv/Lvvnav3g9+5Sva/4nnpF08v4XJ8lK9w6YzwmRPlOx+"
    "REk9zP1PD2/0/EaPsHuKowf54VmOHuenJ/p6qKPnOnq0o6f76QGPnvHrMY+e9Ohhn15f9OmFj9756LV/hr7HkPgbKv8Mof//"
    "D7mPIfrP0P0b0h9D/Z8pAO4aiSkDj1SCZ4pBTD24KQkxVSGmMDxTG27KQ0iFiCkSb6kTN6UipFq8pWDE1IyYsuGpHG8pHjH1"
    "I6aExFSRmEISU0s+ppzMDykqMXWlvGFLdbkpMDE1JqbMPFNpborNUGrbtnSnxBuMm1LMiqcLJUV+TkvdUupTVvtNKYqpRkUp"
    "XSWkO9WQ1tTf0p1iGlRRn6QIVUtlAk9kO864xgQdOH3M5aY54LZ2pYb1cVOuOtO+iqKSkvfpmv+WO1O/27vevfmzSTfMN+Bi"
    "mOvJMRNdCB176UaM6Bt1plLSDcBURGKm/oFod0urZESHp1J2pnk2zTNbaqd+t8rVSmwuWMkSPaSg9nFTX/u86bF93bRWri33"
    "P26bVzmCbinww1yklA3kCt3XpSrX5tR5HG/uz6dbNLpLoxs1ulev2/Xpjr0upei+fbp1r7s3uoGje/jpNpYSG/heDffJfvsP"
    "fvTT/+tH3/7kJx8v2f7NE5agq7Y/MMATDHh22ms9n3HCNLmeFeu6Y/vIco80EYbU7akNcv3Fz8W+HyF+nPjRrHZC/Mj8sNsE"
    "zMdGiBskbpznhoobLW7AuzHjho0b+bnB48aPB6KHQ3MPUDxY8cDFg/g8oPfgxgP9POiRAIxASCLBiITkEphIeCJBioQqELBI"
    "2B4ELxLColzP+ZZjGnNPY07qM1f15rDG3NZn/uvNi435ss882optu/xZhucbvn0Mv36rpEefafMpSYJSBebcXu9esvoXtFsI"
    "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"
    "fibP/yT7pWR/lezHkv1bst/Lpz/M85PJ/jPZryb722Q/nOSfk/12Pvx5sp9P9v/JfkGf/kLPjyj7F336HT1/pOyn9Om/9Pya"
    "sr/Tpx/U84/KflPZnyr7WWX/q+yX9emv9aMf16Rv2PP7+vQHy35iz38s+5V9+pvRD+1b/kb8gwfimDNKIODGGPlfY3NEAI0x"
    "dqLSYD/JXIAJofLxNhQEVvIAGJEwGxslgmAMgZtFTgDvYJgMLG7RB1+oc6XDaXOTQvk7eFZqZ/G5cDhYOmjhZICDGZMYmxcY"
    "NHB4TwVAt4RLHDz47WZQUfHfvvFRcmg5MSBQSfU76xsDnh6+H8aTpCFbspH+YbATiHqeCVfH8yeMgRikgtADVN4YSY3VqU5s"
    "RnLpJRF19bBF+5UnbUsSxPwJY5VjUHpIDVrxNSaQ6hyezLf8SRCNEsSJCQrs/Yx2Vjy3EyNCDZLO0kRfhb89vrvUhEuqr+zW"
    "kpKGm6EiFThcMnqIXjvCvSxSikOk7CHmnSfaRdp0uHAozN62+JoKxVdPHX7tXzvy0N+7nEijaJCj7DspZxSZ8iH3wNx/5Pdg"
    "IR/vJ0/sndrc9Gk7MLwdraXduZ6LLJbskILIphw0ILjtFzjGi+ldS3fjqU8KnTVJgIpewwk1YsG1J2nPHlFwDw+vg01lYbhG"
    "GootkYvDMjmM7wq0g2PiXldw7ekJH7mD3KvLnQjgDfD7d+DCPZ4rhTnSK2Xz/ROuPB8kmw+W97groL7yuu/74MV9d9FZSJ1Y"
    "JEooMTPxgK2ldYdlMLKwxY0Ls0KRfyWwPHje0E1F+F3NjfGPcGk56+kHeW0Vd1e4k6MhZlSd1BVawhQD72s2rmqLu0xNd5lG"
    "H62lnYh50jGOTeV3qo0IHoVTGseLGGfc5NhBoOF2cnsx38YduPCk5f62Jvclw2oJ19CtMMsldQ1XRU9X18Fl17PmKmWU/eXf"
    "/Jtf/uyf/UwYAoPzn//ut3/5K5qrCD7tH4RZdgPUIInN78H6fvT1Ifi90bPi6sNJMztvZqfOT2fP7ASanUOz02h2Jn1Optn5"
    "9NMp9TmrZifWT+dWS46xzxn200n2Oc9mp9pPZ9vshJudc7PTbnbmfU6+2fn30yk4tqvsRPyDc/FzOs7OyNlJOTsvZ6fm7Oyc"
    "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"
    "Ducr7chfeOtej9+CC0XjiOEiUDmqw2qkMb64MRr24kWt7qvfgJ1Hb3l36xdhBfl493fvUB5EKYahPnj7BUHbnlv7w+aXHrm4"
    "D2t0ZT9xGXIFlWHaN+7kSp+oTb1pr2vc4JRz3t0Esfu4YwH2L9WFi0F3er/vNeI+MU7vNzzs3en9hvMDOL3d8OBlVhioMB1u"
    "3pNv9Lun5/j+fi6benKN4ZQVkEsupZPX6NJ7SPdSpL1pT9nRIZVRXZL9VNbzU/nbv/qLv/s//+hXQ5D/9GZ7/8M/+9lJZd54"
    "qo0t+TPP+/WYgMRd6m9sO9HdTYJxkpvK7K7yXU6yinjkq4T6xn6oLudsRSzq8qxAXerx5eVQjx8vh3ocdY7XuWllfIkvpEBx"
    "38Pl1xH46q7B374+dB41eO7iGaa+feLjuDqO/rukcLFmlbD5b3HUe6oXxOS6eWLCnwh14KOKOvQVvbvLpG+p6kwKMxM+Sm7y"
    "mPQn9TFpi+aS5rhT8BB2ysMmc/B0XCmRXFwoec3W6b7SUvlxLP/HifggN+tM+Ht6hq8Jf1JPmSXsl0/4XrmGfcIn1FXs91kn"
    "6nf6vaKfRjeYW95ogr940CR9MVwIbjtY4Mg91MLXldj1WLPJxAw8aWIWxpg3mpXN2y9Rp7P+UD9ZRyaz+9tKM1l33Gkmm4gx"
    "ORhzo0m6O67x28J2zPHy9lfUcbbOKAc+0efn9jPp9lN8fArHZHs7MM+hPxbjY2Gy57P2YZ1Bs/6Ez50nELvvZXTJ4Dty/CEq"
    "b45t9e+F8kY/aP22c6x6wroA6Ns1zocS87aHC5bmhifZ4vysnFeN7hCaY1gjM9WZXDsl5iewXL+64xrrdHFtYk2tqLN5S5iO"
    "cUpgrTXtD/Ch9jOFa2dtrrVNMZTrYm2utUV3ONVZXF+dLnPsD8t9vS+M82b5VN/W5j4DGR77T6XUzH3JpeKHu+9dLXBhf7Dv"
    "mePvg314oMTwoOLR/ZBxJtfhwQLDg5NdQHTxYgm7sOLypmNzXLzOcDwpurCOyy7DSRNe+aH0MjxAYHhAnUugFHAePt6fEr/t"
    "/O30ckhBw8uvyLRS/cU+o7yl8oyL4/usyTa7Y3O8ArtE5EH1wwNJ1I6Pm6c3Hh5sMjw4n2PL9jefNRz3hLf3/9bxyx3xpiTY"
    "HI8Yn81vMdUOv4WLHvd7fX/UoQ/2/QOP3h4eATkGPowPukfG82EDH8lfhnUm6xfH1evj5ZdjlDfHt9PDyxvxcVwdt2hn8FnT"
    "8YjnTpbvaMcV84FvnXvLcdHLcXE8HXfH9108RyDLPYvgcCnN2SYubq6YX46P4+14e53h2Py3PX7bvM7ns4CPY7xX935iPKvj"
    "pQk6Oj9wc4zx398facG64R8J2h3nhB8wfDm1iMp9pkBF5GTxA4bKwEbl94BqyJXiwj6IrH+P+wErKMsPFe0j2mlsp/EqOjwX"
    "G6wnqt/525ba2f5cS/i7HGY1J34fnmpnOH3KgMna2e7HhjLeJ+iGMt5XM6zAF//B70/QLEHOAC2TK6Qm+ITcDXdaDdfACQ4h"
    "d92bJjfcV9/3WdBFXlnnkpi7DQo6M9idoFUDYRYUc+BmhW4P/EvQ6KFzSA8HO1Vxo9iAvQWbhzshD89C5S/u+HuuuHe/sOt8"
    "7ny688Olf37Lkb6ZLwI3lAwoNPn9fII7/c2AdvMaSr7HrklHY5Kb1qJ8VBhnpTqTstiWTN2kqCm3oUV/kvn1cJFQOjcP0051"
    "+MWH6vmLG9XhPJSn872PibVype0xBw2Ey7E5bo6nL5VbB5uwHzpz0rjYU/nlHq+dXqvfxyPCRdzrcCKMGyISvMshQtZO0RJ1"
    "4JnY8crm7jeQAYZjyAZGK4fOcZUDr3u2+lfzAE+eU07WoLN18JwajpefI9XxDjz99o2ZCtU4nfjc5g/WLDgeYGYfP9UlAk1e"
    "JVqI6ItTvoYIBLF/hzZXV5LpX+djEk5uNNMnpCxxYw2aS83xwEZzjyH3qenYZn1dOEmAq4gkc3hg6nCS+//4P/1P/qP/H6Mx"
    "2yk="
)

SOURCE = "geography"
LEGACY_VERSION = "geography-prefectures-1"
MAP = json.loads(decompress(b64decode(MAP_DATA)))
PREFECTURES = {p["id"]: p for p in MAP}
REGIONS = [
    ("north", "ほっかいどう・とうほく", 1, 7),
    ("kanto", "かんとう", 8, 14),
    ("chubu", "ちゅうぶ", 15, 23),
    ("kinki", "きんき", 24, 30),
    ("chugoku", "ちゅうごく", 31, 35),
    ("shikoku", "しこく", 36, 39),
    ("kyushu", "きゅうしゅう・おきなわ", 40, 47),
    ("all", "ぜんこく47とどうふけん", 1, 47),
]
LEGACY_MENUS = {
    f"geography.prefecture.{code}": {
        "menu_id": f"geography.prefecture.{code}", "category_id": code,
        "label": name, "category_label": name, "difficulty_id": "puzzle",
        "difficulty_order": 1, "progression_group_id": f"geography.{code}",
        "skill_ids": ["geography.prefecture.location_name"],
        "prefectures": [f"{i:02}" for i in range(lo, hi + 1)],
        "mode_options": ["challenge"], "assessment_method": "automatic",
        "estimated_duration_ms": (hi - lo + 1) * 40_000, "duration_basis": "provisional",
        "question_count_default": hi - lo + 1, "planned_question_count": hi - lo + 1,
        "supports_direct_launch": True, "is_active": True, "next_menu_ids": [],
        "selection_instructions": ["ピースを日本地図にはめる", "都道府県の名前をえらぶ"],
    }
    for code, name, lo, hi in REGIONS
}


def iso(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse(value):
    if not isinstance(value, str) or len(value) > 32:
        raise ValueError("invalid timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("missing timezone")
    return result.astimezone(timezone.utc)


def medal_grade(correct, total):
    if total <= 10:
        return ("gold", "silver", "bronze")[total - correct] if total - correct <= 2 else "white"
    return next((name for name, pct in (("gold", 90), ("silver", 80), ("bronze", 70))
                 if correct * 100 >= total * pct), "white")


def build_legacy_records(raw, profile, assignment=None, now=None):
    attempt = UUID(raw["id"])
    if attempt.version != 4:
        raise ValueError("invalid attempt")
    menu = LEGACY_MENUS[raw["menu"]]
    started, ended = parse(raw["started"]), parse(raw["ended"])
    now = now or datetime.now(timezone.utc)
    if ended < started or ended > now + timedelta(minutes=5):
        raise ValueError("invalid attempt time")
    status = raw["status"]
    questions = raw["questions"]
    total = menu["question_count_default"]
    if (status not in ("completed", "abandoned") or not isinstance(questions, list)
            or len(questions) > total or (status == "completed" and len(questions) != total)):
        raise ValueError("invalid completion")
    records = []

    def add(kind, at, payload, *, question=None, occurrence=None, segment=None):
        records.append((at, kind, payload, question, occurrence, segment))

    plan_id = None
    if raw.get("assignment") and assignment and assignment["plan_item_id"] == raw["assignment"]:
        if assignment["menu_id"] == menu["menu_id"] and assignment["content_version"] == LEGACY_VERSION:
            plan_id = assignment["plan_item_id"]
    start = dict(menu_id=menu["menu_id"], category_id=menu["category_id"],
                 difficulty_id=menu["difficulty_id"], mode="challenge",
                 planned_question_count=total, settings_snapshot={"activity": "map_and_name"})
    if plan_id:
        start["plan_item_id"] = plan_id
    add("session_started", started, start)
    seen = set()
    correct = answered = 0
    previous = started
    for index, item in enumerate(questions):
        ident = item["id"]
        if ident not in menu["prefectures"] or ident in seen:
            raise ValueError("invalid prefecture")
        seen.add(ident)
        at = parse(item["shown"])
        if not previous <= at <= ended:
            raise ValueError("invalid item time")
        qid = f"geography.prefecture.{ident}"
        item_kwargs = {"question": qid, "occurrence": str(uuid5(attempt, f"item:{ident}"))}
        options = item["options"]
        if len(options) != 4 or len(set(options)) != 4 or ident not in options or not set(options) <= PREFECTURES.keys():
            raise ValueError("invalid options")
        add("item_presented", at, dict(presentation_kind="first", parent_occurrence_id=None,
            order=index+1, answer_exposed_before=False, choice_order=options), **item_kwargs)
        placements = []
        hinted = False
        regional_zoom = False
        choice = item.get("choice")
        actions = item["actions"]
        if len(actions) > 120:
            raise ValueError("too many item actions")
        for action in actions:
            stamp = parse(action["at"])
            if not at <= stamp <= ended:
                raise ValueError("invalid activity time")
            at = stamp
            if action["type"] == "hint" and not hinted:
                hinted = True
                add("support_used", at, {"support_type": "hint", "hint_step": 1}, **item_kwargs)
            elif action["type"] == "zoom":
                regional_zoom = menu["category_id"] == "all"
                add("learning_activity", at, {"activity": "map_zoom"}, **item_kwargs)
            elif action["type"] == "placement" and ident not in placements:
                target = action.get("target")
                if target is not None and target not in PREFECTURES:
                    raise ValueError("invalid placement")
                placements.append(target)
                add("learning_activity", at, {"activity": "map_placement", "selected_prefecture_id": target,
                    "placement_index": len(placements), "is_correct": target == ident}, **item_kwargs)
            else:
                raise ValueError("invalid activity")
        if choice is not None:
            if choice not in options or not placements or placements[-1] != ident:
                raise ValueError("invalid answer")
            stamp = parse(item["answered"])
            if not at <= stamp <= ended:
                raise ValueError("invalid answer time")
            at = stamp
            used_help = hinted or regional_zoom
            right = choice == ident and placements[0] == ident and not used_help
            correct += int(right)
            answered += 1
            add("response_submitted", at, dict(response_index=1, response_status="answered",
                assessment_method="automatic", is_correct=right, input_method="map_and_choice",
                response_value={"choice_id": choice, "name_correct": choice == ident,
                                "first_placement_correct": placements[0] == ident},
                support_before_response={"hint_count": int(used_help), "explanation_seen": False,
                    "answer_seen": False, "worked_example_seen": False, "parent_help": False},
                answer_latency_ms=int((at-parse(item["shown"])).total_seconds()*1000)), **item_kwargs)
        elif status == "completed" or index != len(questions) - 1:
            raise ValueError("missing answer")
        previous = at
    intervals = raw["intervals"]
    if not isinstance(intervals, list) or len(intervals) > 500:
        raise ValueError("invalid interval count")
    previous = started
    for index, pair in enumerate(intervals):
        lo, hi = map(parse, pair)
        ms = round((hi-lo).total_seconds()*1000)
        if not previous <= lo < hi <= ended or ms > 180_000:
            raise ValueError("invalid interval")
        previous = hi
        add("time_interval_closed", hi, dict(start_at=iso(lo), end_at=iso(hi), active_ms=ms,
            timing_quality="complete", phase="other"), segment=str(uuid5(attempt, f"interval:{index}")))
    add("session_ended", ended, dict(status=status, answered_count=answered, first_correct_count=correct))
    events = []
    for sequence, (when, kind, payload, question, occurrence, segment) in enumerate(
            sorted(records, key=lambda row: row[0]), start=1):
        event = dict(schema_version=1, source_app=SOURCE, profile_id=profile,
            attempt_id=str(attempt), event_id=str(uuid5(attempt, f"event:{sequence}")),
            app_version="1.0.0", content_version=LEGACY_VERSION, event_type=kind,
            occurred_at=iso(when), sequence=sequence, question_id=question,
            occurrence_id=occurrence, segment_id=segment, payload=payload)
        event["event_hash"] = hashlib.sha256(json.dumps(event, sort_keys=True,
            ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        events.append(event)
    medal = None
    if status == "completed":
        medal = dict(source_app=SOURCE, profile_id=profile, attempt_id=str(attempt),
            category_key=menu["category_id"], category_label=menu["label"], stamp_char="地",
            reading="ち", difficulty="puzzle", correct_count=correct, total_count=total,
            grade=medal_grade(correct, total), finished_at=iso(ended))
    return events, medal

PREFECTURE_DATA = """
01|札幌市|さっぽろし|根釧台地|こんせんだいち|台地|43.39,144.79|酪農|らくのう|夏でもすずしい道東の気候|広い土地を牧草地にして、牛のえさを育てる|日本の北にある北海道。その東の根釧台地は夏もすずしく、広い土地が牧草地に使われています。牧草を牛のえさにして、乳牛を飼う酪農が行われています。
02|青森市|あおもりし|津軽平野|つがるへいや|平野|40.73,140.42|りんご栽培|りんごさいばい|津軽のすずしい気候|平野のまわりにも果樹園をつくる|津軽地方では、すずしい気候のもと、平野のまわりなどに果樹園が広がり、りんごが作られています。
03|盛岡市|もりおかし|北上川|きたかみがわ|川|39.38,141.13|米づくり|こめづくり|川にそって平らな土地がある|用水路で田に水を引く|北上川にそった平らな土地に田が広がり、川などから用水路で水を引いて米を作ります。
04|仙台市|せんだいし|仙台平野|せんだいへいや|平野|38.25,140.98|米づくり|こめづくり|海の近くまで平らな土地が広がる|水をためられる田を広くつくる|太平洋に面する仙台平野には平らな土地が広がり、水を引いて田を作ることができます。
05|秋田市|あきたし|横手盆地|よこてぼんち|盆地|39.32,140.47|米づくり|こめづくり|山に囲まれた盆地の底に平らな土地がある|盆地の平地に田をつくり、水を引く|横手盆地では、まわりを山に囲まれた平らな土地に田が広がり、水を引いて米を育てます。
06|山形市|やまがたし|山形盆地|やまがたぼんち|盆地|38.36,140.32|さくらんぼ栽培|さくらんぼさいばい|盆地のふちに水はけのよい土地がある|ふちの斜面などを果樹園にする|山形盆地のふちには水はけのよい土地があり、さくらんぼを育てる果樹園があります。
07|福島市|ふくしまし|福島盆地|ふくしまぼんち|盆地|37.80,140.44|もも栽培|ももさいばい|盆地のふちに日当たりのよい斜面がある|斜面などを果樹園にする|福島盆地のふちの日当たりのよい斜面などに果樹園が広がっています。県内では、盆地の周りに加え、須賀川市や会津美里町にもももの産地があります。
08|水戸市|みとし|霞ヶ浦|かすみがうら|湖|36.04,140.37|れんこん栽培|れんこんさいばい|湖のまわりに水を使いやすい平地がある|水を張った畑でれんこんを育てる|霞ヶ浦のまわりでは、水を張った畑で、れんこんになるハスを育てています。
09|宇都宮市|うつのみやし|那須高原|なすこうげん|高原|37.06,140.01|酪農|らくのう|高原は夏も比較的すずしい|牧草を育てて乳牛を飼う|那須の高原などでは、すずしい環境を生かして牧草を育て、乳牛を飼うところがあります。
10|前橋市|まえばしし|嬬恋高原|つまごいこうげん|高原|36.53,138.49|キャベツ栽培|きゃべつさいばい|標高が高く、夏も比較的すずしい|高原の畑で夏にキャベツを育てる|嬬恋村では、標高が高く夏もすずしい気候を生かし、夏に収穫するキャベツを育てます。
11|さいたま市|さいたまし|利根川|とねがわ|川|36.23,139.26|ねぎ栽培|ねぎさいばい|深谷付近の川沿いに畑をつくれる平地がある|水はけのよい畑で育てる|利根川に近い深谷には、ねぎを育てる畑があります。水はけのよい土は、ねぎの栽培に向いています。
12|千葉市|ちばし|九十九里浜|くじゅうくりはま|海岸|35.59,140.48|いわし漁|いわしりょう|太平洋に面した長い海岸がある|港を拠点に、沖へ船を出して魚をとる|九十九里浜は太平洋に面しています。近くの港を拠点に、沖でいわしなどをとる漁業が行われてきました。
13|新宿区|しんじゅくく|狭山丘陵|さやまきゅうりょう|丘陵|35.77,139.39|東京狭山茶|とうきょうさやまちゃ|丘陵のまわりに畑がある|木の葉を摘み、加工してお茶にする|瑞穂町など、狭山丘陵に近い地域の畑では茶の木を育て、摘み取った葉をお茶に加工します。
14|横浜市|よこはまし|相模湾|さがみわん|湾|35.26,139.43|しらす漁|しらすりょう|相模湾に面した沿岸がある|海岸近くの海で船を使い、しらすをとる|相模湾の沿岸では、海岸近くを泳ぐしらすを、船から網を使ってとります。
15|新潟市|にいがたし|越後平野|えちごへいや|平野|37.67,139.01|米づくり|こめづくり|信濃川などが流れる広い平野がある|水路や排水の仕組みを整えて田をつくる|越後平野では、広く平らな土地に水路や排水の仕組みを整え、田をつくって米を育てています。
16|富山市|とやまし|砺波平野|となみへいや|平野|36.63,136.97|米づくり|こめづくり|庄川が山から平野へ流れ出る|用水路を使って田に水を届ける|砺波平野では、庄川から取り入れた水などを用水路で田に運び、米を育てています。
17|金沢市|かなざわし|河北潟|かほくがた|湖|36.66,136.67|れんこん栽培|れんこんさいばい|潟の近くに水が使える低い土地がある|水田を利用した畑でハスを育てる|河北潟周辺を含む金沢の一部では、水を使う畑でハスを育て、加賀れんこんを収穫します。
18|福井市|ふくいし|越前海岸|えちぜんかいがん|海岸|35.91,135.95|越前がに漁|えちぜんがにりょう|日本海に面し、沖に深い海がある|港から沖へ出て、海底近くのかにをとる|越前海岸などの漁港から日本海へ出て、海底近くにすむズワイガニをとります。
19|甲府市|こうふし|甲府盆地|こうふぼんち|盆地|35.64,138.65|ぶどう栽培|ぶどうさいばい|盆地に日当たりや水はけのよい場所がある|盆地のふちなどに果樹園をつくる|甲府盆地のふちなどでは、日当たりと水はけのよい場所を使い、ぶどうを育てます。
20|長野市|ながのし|千曲川|ちくまがわ|川|35.98,138.56|レタス栽培|れたすさいばい|千曲川上流の高い土地は夏も比較的すずしい|高原の畑で夏にレタスを育てる|千曲川上流の川上村では、高い土地のすずしさを生かして、夏に出荷するレタスを育てます。
21|岐阜市|ぎふし|長良川|ながらがわ|川|35.44,136.78|あゆ漁・鵜飼|あゆりょう・うかい|あゆがすむ川が流れる|川であゆをとり、鵜飼の伝統を残す|長良川にはあゆがすみます。岐阜市では鵜という鳥で魚をとる鵜飼が伝統として続いています。
22|静岡市|しずおかし|牧之原台地|まきのはらだいち|台地|34.82,138.14|茶の栽培|ちゃのさいばい|広く、水はけがよい台地がある|台地に茶畑を広げる|牧之原台地の水はけのよい土地には茶畑が広がり、茶の葉を摘んで加工します。
23|名古屋市|なごやし|渥美半島|あつみはんとう|半島|34.65,137.19|メロン栽培|めろんさいばい|海に囲まれた、比較的あたたかい半島がある|温室で温度などを調整して作物を育てる|渥美半島では比較的あたたかい気候を生かし、温室で温度などを調整してメロンを育てます。
24|津市|つし|英虞湾|あごわん|湾|34.31,136.81|真珠の養殖|しんじゅのようしょく|海岸が入り組み、湾の内側では波が比較的おだやか|いかだなどから貝をつるして育てる|英虞湾では、おだやかな海を利用し、貝を育てて真珠を作ります。
25|大津市|おおつし|琵琶湖|びわこ|湖|35.23,136.08|湖の漁・ふなずし|みずうみのりょう・ふなずし|淡水の湖にフナなどの魚がすむ|湖で魚をとり、加工して保存する|琵琶湖の魚を塩と米で発酵させて保存する工夫から、ふなずしが伝わっています。
26|京都市|きょうとし|宇治川|うじがわ|川|34.89,135.82|宇治茶|うじちゃ|宇治川近くの山あいに傾いた畑がある|茶の木を畑で育て、葉を加工する|宇治やその周辺の山あいの畑では茶の木を育て、葉を摘んで加工します。
27|大阪市|おおさかし|大阪平野|おおさかへいや|平野|34.62,135.59|八尾若ごぼう|やおわかごぼう|平野に野菜を育てる畑がある|市街地に近い畑でも野菜を育てる|大阪平野の八尾では、市街地に近い畑でも野菜が作られ、八尾若ごぼうが知られています。
28|神戸市|こうべし|淡路島|あわじしま|島|34.32,134.83|たまねぎ栽培|たまねぎさいばい|瀬戸内海にある比較的あたたかい島|平地の田畑を季節ごとに使う|淡路島の南部では、比較的あたたかい気候のもと、米を作った田などで、たまねぎを育てることがあります。
29|奈良市|ならし|吉野川|よしのがわ|川|34.35,135.68|かき栽培|かきさいばい|吉野川近くの山の斜面に日当たりのよい所がある|斜面などを果樹園にする|吉野川沿いの五條では、山の斜面などにある果樹園で、かきを育てています。
30|和歌山市|わかやまし|有田川|ありだがわ|川|34.08,135.22|みかん栽培|みかんさいばい|川のまわりの山に日当たりのよい斜面がある|斜面に段々畑をつくる|有田川の周辺では、日当たりのよい斜面などに段々畑をつくり、みかんを育てます。
31|鳥取市|とっとりし|鳥取砂丘|とっとりさきゅう|砂丘|35.54,134.24|らっきょう栽培|らっきょうさいばい|海岸近くに水はけのよい砂地がある|砂地を畑にし、水を補いながら育てる|鳥取砂丘の近くでは、水はけのよい砂地を畑にして、必要な水を補いながららっきょうを育てます。
32|松江市|まつえし|宍道湖|しんじこ|湖|35.45,132.93|しじみ漁|しじみりょう|湖で川の水と海の水が混じる|湖底にすむしじみをとる|宍道湖は川の水と海の水が混じる湖で、その環境にすむヤマトシジミをとります。
33|岡山市|おかやまし|岡山平野|おかやまへいや|平野|34.65,133.92|白桃の栽培|はくとうのさいばい|平野の周辺に日当たりのよい土地がある|果樹園で桃を育てる|岡山平野の周辺など、日当たりのよい果樹園で白桃を育てています。
34|広島市|ひろしまし|広島湾|ひろしまわん|湾|34.30,132.40|かきの養殖|かきのようしょく|島が多く湾の波が比較的おだやか|いかだからかきをつるして育てる|広島湾では、おだやかな海を生かし、いかだからかきをつるして育てます。
35|山口市|やまぐちし|関門海峡|かんもんかいきょう|海峡|33.96,130.96|ふぐの加工・流通|ふぐのかこう・りゅうつう|本州と九州の間の海峡に港町がある|港町の市場で集め、加工して各地へ運ぶ|関門海峡に面した下関では、各地のふぐを市場に集め、加工して出荷します。
36|徳島市|とくしまし|吉野川|よしのがわ|川|34.10,134.54|なると金時の栽培|なるときんときのさいばい|吉野川の河口に近い海岸に砂地がある|水はけのよい砂の畑でいもを育てる|鳴門などでは、海岸に近い水はけのよい砂地の畑で、さつまいものなると金時を育てます。
37|高松市|たかまつし|讃岐平野|さぬきへいや|平野|34.22,133.94|米づくりとため池|こめづくりとためいけ|瀬戸内側で雨が比較的少ない|ため池などに水をため、田に送る|雨が比較的少ない讃岐平野では、ため池などで水を確保して、米を育てる田に送ります。
38|松山市|まつやまし|宇和海|うわかい|海|33.25,132.47|真珠の養殖|しんじゅのようしょく|海岸が入り組み、波のおだやかな入江がある|入江で貝をつるして育てる|宇和海では、波が比較的おだやかな入江を使って貝を育て、真珠を作ります。
39|高知市|こうちし|高知平野|こうちへいや|平野|33.55,133.66|なすの施設栽培|なすのしせつさいばい|太平洋沿いで冬も比較的あたたかい|ビニールハウスで作物を育てる|高知平野などでは、冬も比較的あたたかい気候とハウスを利用し、なすなどを育てます。
40|福岡市|ふくおかし|筑後平野|ちくごへいや|平野|33.24,130.55|いちご栽培|いちごさいばい|筑後川のまわりに農地が広がる|ビニールハウスでいちごを育てる|筑後平野では、平地の農地にハウスを設け、温度などを調整していちごを育てます。
41|佐賀市|さがし|有明海|ありあけかい|海|33.14,130.33|のりの養殖|のりのようしょく|潮が満ちた時と引いた時の水位差が大きい|浅い海の支柱に網を張ってのりを育てる|有明海では潮の満ち引きの差を利用し、支柱に張った網が水についたり空気に出たりするようにしてのりを育てます。
42|長崎市|ながさきし|九十九島|くじゅうくしま|島|33.17,129.65|かきの養殖|かきのようしょく|島や入り組んだ海岸に囲まれた海がある|おだやかな海でかきを育てる|九十九島には島や入り組んだ海岸に囲まれた場所があり、その海を生かしてかきを育てます。
43|熊本市|くまもとし|阿蘇山|あそさん|山|32.89,131.08|あか牛の放牧|あかうしのほうぼく|阿蘇の山のまわりに草原が広がる|草原に牛を放し、草を食べさせる|阿蘇では草原を利用して牛を放牧します。人は草刈りなどを行い、草原を保ってきました。
44|大分市|おおいたし|国東半島|くにさきはんとう|半島|33.57,131.59|原木しいたけ|げんぼくしいたけ|半島にクヌギなどの林がある|クヌギの木を原木にしてしいたけを育てる|国東半島の周辺では、林のクヌギを原木として使い、しいたけを育てます。
45|宮崎市|みやざきし|宮崎平野|みやざきへいや|平野|32.01,131.41|きゅうりの施設栽培|きゅうりのしせつさいばい|太平洋沿いで冬も比較的あたたかい|ハウスで温度などを管理して育てる|宮崎平野などでは冬も比較的あたたかい気候を生かし、ハウスできゅうりを育てます。
46|鹿児島市|かごしまし|薩摩半島|さつまはんとう|半島|31.33,130.43|さつまいも栽培|さつまいもさいばい|火山の噴出物が積もった、水はけのよい土地がある|水はけのよい畑でいもを育てる|薩摩半島などでは、水はけのよい土地を畑として使い、さつまいもを育てています。
47|那覇市|なはし|沖縄本島|おきなわほんとう|島|26.47,127.90|さとうきび栽培|さとうきびさいばい|一年を通してあたたかい|畑で茎を育て、しぼった汁から砂糖を作る|沖縄本島などでは、あたたかい気候を生かしてさとうきびを育て、茎の汁から砂糖を作ります。
"""

CAPITAL_DATA = """
01|43.064359,141.347449
02|40.824294,140.740054
03|39.70353,141.152667
04|38.268737,140.872183
05|39.718175,140.103356
06|38.240127,140.362533
07|37.750146,140.466754
08|36.341817,140.446796
09|36.56575,139.883526
10|36.391205,139.060917
11|35.857771,139.647804
12|35.604563,140.123179
13|35.689185,139.691648
14|35.447505,139.642347
15|37.901699,139.022728
16|36.695274,137.211302
17|36.594729,136.62555
18|36.06522,136.221641
19|35.665102,138.568985
20|36.651282,138.180972
21|35.39116,136.722204
22|34.976987,138.383057
23|35.180247,136.906698
24|34.730547,136.50861
25|35.004532,135.868588
26|35.0209962,135.7531135
27|34.686492,135.518992
28|34.69128,135.183087
29|34.685296,135.832745
30|34.224806,135.16795
31|35.503463,134.238258
32|35.472248,133.05083
33|34.66132,133.934414
34|34.396033,132.459595
35|34.185648,131.470755
36|34.065732,134.559293
37|34.34014,134.04297
38|33.841649,132.76585
39|33.55969,133.530887
40|33.606767,130.418228
41|33.249367,130.298822
42|32.744542,129.873037
43|32.790385,130.742345
44|33.2382,131.612674
45|31.91109,131.423855
46|31.560219,130.557906
47|26.211538,127.681115
"""

# 都道府県の県章（Wikimedia Commons、パブリックドメイン）。縮小したPNGを埋め込み、外部通信なしで表示する。
EMBLEM_DATA = (
    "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"
    "qmgabKD/tXQ2yrz5W7n6f/8DhJlj6A=="
)
# 県章の意味。各都道府県の公式サイト・全国知事会「都道府県のシンボル」の説明を、子ども向けに短く言いかえたもの。
EMBLEM_MEANINGS = dict(row.split("|", 1) for row in """
01|開拓使（かいたくし）のころの旗の星を、7つの光をもつ「七光星（しちこうせい）」にしたもの。きびしい冬にたえた人たちの心と、北海道の未来を表しているよ。
02|青森県の地形（ちけい）をもとにしたマーク。深い緑色は、のびていく希望と未来を表しているよ。
03|「岩」の字をもとにしたマーク。住みよいふるさとへ進む岩手県を表しているよ。
04|県の花「ミヤギノハギ」を図にして、「み」の字を表しているよ。3枚の葉には、発展・協力・ふるさとを大切にする心がこめられているよ。
05|カタカナの「ア」をもとにしたマーク。県が発展していく姿を表しているよ。
06|3つの山の形で、県の山々を表しているよ。同時に、最上川（もがみがわ）の流れも表しているよ。
07|「ふくしま」の「ふ」の字をもとにしたマーク。みんなが仲よく協力して、発展していく姿を表しているよ。
08|開きはじめたバラのつぼみの形。茨城の「茨（うばら）」はバラのことで、県の名前とつながりがあるよ。
09|「栃」の字をもとにしたマーク。3本の矢印は、「木」の昔の字の形からとったものだよ。
10|まん中に「群」の古い字、まわりに赤城山（あかぎさん）・榛名山（はるなさん）・妙義山（みょうぎさん）の3つの山をおいているよ。
11|まが玉16個を丸くならべた形。まが玉は昔の人が大切にした玉で、太陽や力強さを表しているよ。
12|カタカナの「チ」と「ハ」を組み合わせた形だよ。
13|太陽を中心に、6つの方向へ光が出ているようす。日本の中心として発展する東京を表しているよ。
14|「神奈川」の「神」の字をもとにしたマークだよ。
15|まん中に「新」の字、そのまわりに「ガタ」の字を丸くならべた形。みんなの和と希望を表しているよ。
16|富山のシンボルの立山（たてやま）の形のまん中に、「と」の字をおいているよ。
17|「石川」の字と、石川県の形をもとにしたマーク。県の旗にも使われているよ。
18|カタカナの「フクイ」を丸くしたマーク。ふた葉から若葉が出てくる姿に似ていて、発展の願いがこめられているよ。
19|まわりは富士山と武田菱（たけだびし）。まん中は3つの「人」の字で「山」の形を作り、和と協力を表しているよ。
20|カタカナの「ナ」を丸くして、飛ぶ鳥の形にしたもの。上は山、下は湖にうつる山を表しているよ。
21|「岐」の字をもとにして、丸でかこんだマーク。丸は平和とまるくおさまることを表しているよ。
22|富士山と静岡県の形を、曲線で表したマーク。力強く前に進む姿を表しているよ。
23|「あいち」の字をもとにしたマーク。太平洋からのぼる朝日と波を表しているよ。
24|「みえ」の「み」の字を力強くデザインしたもの。有名な真珠（しんじゅ）も表しているよ。
25|カタカナの「シガ」を図にしたもの。まん中の丸いところは琵琶湖（びわこ）だよ。
26|6枚の葉の形のまん中に、「京」の字を人の形のようにおいているよ。みんなのまとまりを表しているよ。
27|豊臣秀吉（とよとみひでよし）の「千成（せんなり）びょうたん」を図にしたもの。上にのびる3つの丸は、希望・繁栄（はんえい）・調和を表しているよ。
28|「兵庫」の「兵」の字をもとにしたマークだよ。
29|カタカナの「ナ」をもとにしたマーク。外の丸は大和（やまと）の自然、内の丸は和の心を表しているよ。
30|「わかやま」の「ワ」の字をデザインしたもの。みんなの和と、どんどん広がる発展を表しているよ。
31|飛ぶ鳥の姿を、「とっとり」の「と」の字の形にしたもの。自由と平和を表しているよ。
32|雲の形にした「マ」の字を4つ組み合わせて、「シマ」と読むよ。みんなのまとまりを表しているよ。
33|「岡」の字を丸くデザインしたもの。みんなが力を合わせることを表しているよ。
34|「ひろしま」の「ヒ」の字をもとにしたマーク。丸は、みんなの和と団結（だんけつ）を表しているよ。
35|「山口」の字を、はばたく鳥の形にしたものだよ。
36|「とくしま」の「とく」の字と、飛ぶ鳥を組み合わせた形だよ。
37|「カガワ」の「カ」の字をもとに、香川の山の形と、オリーブの葉を表しているよ。
38|赤は太陽とみかん、緑は石鎚山（いしづちさん）などの自然、青は瀬戸内海（せとないかい）を表しているよ。
39|「とさ」の字をもとにしたマーク。まん中の白いところは「高知」の「コ」だよ。
40|ひらがなの「ふ」と「く」を、梅の花の形にしたもの。5枚の花びらには平和や発展の願いがこめられているよ。
41|3つの力を合わせた形。「三つの力（さか）」で「さが」を表しているよ。
42|「ながさき」の「N」と、平和の鳥「はと」をデザインしたものだよ。
43|カタカナの「ク」の字と、九州の形をもとにしたマーク。まん中の丸は、九州のまん中にある熊本県だよ。
44|「大」の字を3つ組み合わせて丸くしたもの。力を合わせて平和に発展することを表しているよ。
45|「日向（ひゅうが）」の字をもとに、「日」から「向」が3つの方向にのびる形だよ。
46|鹿児島県の形をもとにしたマーク。まん中の丸は、火の島「桜島（さくらじま）」だよ。
47|外の丸は海、白い丸は「おきなわ」の「O」と人の輪、内の丸は発展を表しているよ。
""".strip().splitlines())
EMBLEM_NAMES = {"13": ("紋章", "もんしょう"), "17": ("マーク", "まーく")}
# 4問目「このマークは、何を表している？」の選択肢。県名をそのまま書かず、形や意味で選べるようにする。
# pid|選択肢|よみ|なかま（ちがうなかまの意味を、まちがいの選択肢にする）
EMBLEM_QUIZ = {row.split("|")[0]: tuple(row.split("|")[1:]) for row in """
01|7つの光をもつ星|ななつのひかりをもつほし|sky
02|県の形とのびていく希望|けんのかたちとのびていくきぼう|shape
03|県の名前の漢字1字|けんのなまえのかんじいちじ|kanji
04|県の花ハギと「み」の字|けんのはなはぎと「み」のじ|plant
05|カタカナの「ア」|かたかなの「あ」|kana
06|3つの山と川の流れ|みっつのやまとかわのながれ|mountain
07|「ふ」の字とみんなの協力|「ふ」のじとみんなのきょうりょく|kana
08|開きはじめたバラのつぼみ|ひらきはじめたばらのつぼみ|plant
09|漢字1字と3本の矢印|かんじいちじとさんぼんのやじるし|kanji
10|古い字と3つの山|ふるいじとみっつのやま|mountain
11|16個のまが玉|じゅうろっこのまがたま|object
12|カタカナ2文字の組み合わせ|かたかなふたもじのくみあわせ|kana
13|太陽と6つの方向への光|たいようとむっつのほうこうへのひかり|sky
14|県の名前の漢字1字|けんのなまえのかんじいちじ|kanji
15|漢字とカタカナでつくる丸|かんじとかたかなでつくるまる|kanji
16|立山の形と「と」の字|たてやまのかたちと「と」のじ|mountain
17|県の名前の字と県の形|けんのなまえのじとけんのかたち|shape
18|ふた葉から出る若葉|ふたばからでるわかば|plant
19|富士山と3つの「人」の字|ふじさんとみっつの「ひと」のじ|mountain
20|飛ぶ鳥と湖にうつる山|とぶとりとみずうみにうつるやま|bird
21|漢字1字と平和の丸|かんじいちじとへいわのまる|kanji
22|富士山と県の形|ふじさんとけんのかたち|mountain
23|海からのぼる朝日と波|うみからのぼるあさひとなみ|sky
24|「み」の字と真珠|「み」のじとしんじゅ|object
25|まん中に大きな湖|まんなかにおおきなみずうみ|water
26|6枚の葉と人の形の字|ろくまいのはとひとのかたちのじ|plant
27|千成びょうたん|せんなりびょうたん|object
28|県の名前の漢字1字|けんのなまえのかんじいちじ|kanji
29|自然の丸と和の心の丸|しぜんのまるとわのこころのまる|circle
30|「ワ」の字と広がる発展|「わ」のじとひろがるはってん|kana
31|飛ぶ鳥の形の「と」の字|とぶとりのかたちの「と」のじ|bird
32|雲の形の4つの「マ」|くものかたちのよっつの「ま」|sky
33|丸い漢字と力を合わせる心|まるいかんじとちからをあわせるこころ|kanji
34|「ヒ」の字とみんなの和|「ひ」のじとみんなのわ|kana
35|はばたく鳥の形の字|はばたくとりのかたちのじ|bird
36|字と飛ぶ鳥の組み合わせ|じととぶとりのくみあわせ|bird
37|山の形とオリーブの葉|やまのかたちとおりーぶのは|plant
38|太陽とみかんと海の色|たいようとみかんとうみのいろ|color
39|まん中の白い「コ」の字|まんなかのしろい「こ」のじ|kana
40|梅の花の形|うめのはなのかたち|plant
41|3つの力を合わせた形|みっつのちからをあわせたかたち|object
42|「N」の字と平和のはと|「えぬ」のじとへいわのはと|bird
43|九州の形とまん中の丸|きゅうしゅうのかたちとまんなかのまる|shape
44|同じ漢字3つでつくる丸|おなじかんじみっつでつくるまる|kanji
45|「日」から3方向にのびる形|「ひ」からさんほうこうにのびるかたち|kanji
46|県の形と火の島|けんのかたちとひのしま|shape
47|海と人の輪|うみとひとのわ|circle
""".strip().splitlines()}
EMBLEMS = {
    pid: {"src": "data:image/png;base64," + data,
          "credit_url": "https://commons.wikimedia.org/wiki/File:" + file}
    for pid, (data, file) in json.loads(decompress(b64decode(EMBLEM_DATA))).items()
}

PREVIOUS_VERSION = "geography-prefecture-discovery-2"
ARCHIVE_VERSION = "geography-prefecture-discovery-3"
DESCRIPTIVE_VERSION = "geography-prefecture-discovery-4"
TWO_QUESTION_VERSION = "geography-prefecture-discovery-5"
THREE_QUESTION_VERSION = "geography-prefecture-discovery-6"
VERSION = "geography-prefecture-discovery-7"
CATALOG_REVISION = "geography-prefecture-discovery-8:levels-3:symbols-1"
# 年齢の帯は、ホームの年齢設定と単独利用の年齢選択で共通。
AGE_BANDS = [(1, 6, 2), (7, 7, 4), (8, 9, 6), (10, 10, 8), (11, 100, 10)]
SKILLS = {
    "map": "位置と地形",
    "capital": "都道府県名と都道府県庁所在地",
    "industry": "特産品と産業",
    "reasoning": "位置・気候・土地利用と産業のつながり",
    "emblem": "都道府県の県章（マーク）",
}
PREFECTURE_INFO = {}
for row in PREFECTURE_DATA.strip().splitlines():
    pid, capital, capital_reading, land, land_reading, kind, location, industry, reading, climate, use, link = row.split("|")
    PREFECTURE_INFO[pid] = dict(
        capital=capital, capital_reading=capital_reading, land=land, land_reading=land_reading,
        kind=kind, place=location, industry=industry, industry_reading=reading, climate=climate,
        use=use, link=link, name=PREFECTURES[pid]["name"], reading=PREFECTURES[pid]["reading"],
    )
CAPITAL_POINTS = dict(line.split("|", 1) for line in CAPITAL_DATA.strip().splitlines())


def project(pid, location):
    lat, lon = map(float, location.split(","))
    if pid == "47":
        return [round(523+(lon-122.75)*22, 2), round(444+(27.98-lat)*26, 2)]
    return [round(44+(lon-128.05)*28, 2), round(29+(45.68-lat)*32.5, 2)]


def region_of(pid):
    return next((code, name) for code, name, lo, hi in REGIONS
                if code != "all" and lo <= int(pid) <= hi)


REGION_READINGS = {code: name for code, name, _, _ in REGIONS if code != "all"}
MENUS = {
    f"geography.discovery.{code}.{count}": {
        "menu_id": f"geography.discovery.{code}.{count}", "category_id": f"{code}_{count}",
        "label": f"{'全国' if code == 'all' else name}の都道府県を1つ発見",
        "category_label": "都道府県の発見", "region": code, "region_label": "ぜんこくから" if code == "all" else name,
        "difficulty_id": f"discovery_{count}", "difficulty_order": 1,
        "progression_group_id": f"geography.discovery.{code}", "skill_ids": [f"geography.discovery.{key}" for key in SKILLS],
        "prefectures": [f"{i:02}" for i in range(lo, hi+1)],
        "mode_options": ["challenge"], "assessment_method": "automatic",
        "estimated_duration_ms": 100_000+count*30_000, "duration_basis": "provisional",
        "question_count_default": count, "planned_question_count": count, "age_min": min_age, "age_max": max_age,
        "supports_direct_launch": True, "is_active": True, "next_menu_ids": [],
        "selection_instructions": ["都道府県のピースを地図にはめる", "拡大地図で地形と産業を発見する", "特徴について答える"],
    }
    for code, name, lo, hi in REGIONS
    for min_age, max_age, count in AGE_BANDS
}


PREVIOUS_MENUS = MENUS
TWO_QUESTION_MENUS = {key: {**menu, "age_min": 1, "age_max": 100}
                      for key, menu in PREVIOUS_MENUS.items() if menu["planned_question_count"] == 2}
THREE_QUESTION_SKILLS = ("capital", "map", "industry")
QUIZ_SKILLS = ("capital", "emblem", "map", "industry")
QUIZ_QUESTION_COUNT = len(QUIZ_SKILLS)


# Keep course identifiers stable so the planner can replace the published version.
def quiz_menus(skills, instructions):
    count = len(skills)
    return {menu_id: {
        **previous,
        "difficulty_id": f"discovery_{count}", "question_count_default": count,
        "planned_question_count": count, "estimated_duration_ms": 100_000 + count * 30_000,
        "skill_ids": [f"geography.discovery.{skill}" for skill in skills],
        "selection_instructions": ["都道府県のピースを地図にはめる", *instructions],
    } for menu_id, previous in TWO_QUESTION_MENUS.items()}


THREE_QUESTION_MENUS = quiz_menus(THREE_QUESTION_SKILLS, [
    "拡大地図で県庁所在地・地形・産業を発見する",
    "県庁所在地、地形、産業・特産品から各1問に答える",
])
MENUS = quiz_menus(QUIZ_SKILLS, [
    "拡大地図で県庁所在地と県章・地形・産業を発見する",
    "県庁所在地、県章、地形、産業・特産品から各1問に答える",
])


def previous_discovery_questions(pid):
    info = PREFECTURE_INFO[pid]
    region, region_label = region_of(pid)
    same_region = [p for p in PREFECTURE_INFO if p != pid and region_of(p)[0] == region]
    others = same_region + [p for p in PREFECTURE_INFO if p != pid and p not in same_region]

    def alternative(field):
        correct = info[field]
        return list(dict.fromkeys(PREFECTURE_INFO[p][field] for p in others
                                  if PREFECTURE_INFO[p][field] != correct))[:2]

    def q(code, prompt, answer, distractors, explanation, skill, *, reasoning=False):
        return dict(id=f"geography.discovery.{pid}.{code}", prompt=prompt, explanation=explanation,
                    options=[answer, *distractors], correct="0", skill=skill, reasoning=reasoning)

    def choices(field):
        return [x for x in alternative(field) if x != info[field]]

    kinds = [kind for kind in ("山", "川", "平野", "湖", "台地", "湾") if kind != info["kind"]][:2]
    if pid == "01":
        why = q("why", "なぜ、地図で学んだ地域では酪農がさかんなの？",
                "夏もすずしく、広い牧草地で牛のえさを育てられるから",
                ["夏の暑さをいかして、暖かい温室で牛を育てるから",
                 "海に囲まれていて、海の水を牧草にまけるから"],
                info["link"], "reasoning", reasoning=True)
    else:
        why = q("why", "地図で見た産業と、土地のようすはどうつながっている？",
                info["link"],
                ["土地や水のようすに関係なく、どの場所でも同じ方法で行う。",
                 "土地の使い方より、県庁がある場所だけで決まる。"],
                info["link"], "reasoning", reasoning=True)
    if info["kind"] in {"湾", "海", "海峡", "湖", "海岸"}:
        wrong_site, wrong_use = "雪の多い山の上", "山の林で木を切り出す"
    else:
        wrong_site, wrong_use = "陸地から遠く離れた深い海", "船で沖へ出て魚をとる"
    return [
        q("land", "地図で発見した地形の名前は？", f"{info['land']}（{info['land_reading']}）",
          [f"{name}（{next(x['land_reading'] for x in PREFECTURE_INFO.values() if x['land']==name)}）" for name in choices("land")],
          f"地図で見つけたのは{info['land']}です。", "map"),
        why,
        q("capital", "都道府県庁があるのはどこ？", f"{info['capital']}（{info['capital_reading']}）",
          [f"{name}（{next(x['capital_reading'] for x in PREFECTURE_INFO.values() if x['capital']==name)}）" for name in choices("capital")],
          f"{info['name']}の都道府県庁は{info['capital']}にあります。", "capital"),
        q("industry", "地図で発見した産業や特産品は？", f"{info['industry']}（{info['industry_reading']}）",
          [f"{name}（{next(x['industry_reading'] for x in PREFECTURE_INFO.values() if x['industry']==name)}）" for name in choices("industry")],
          info["link"], "industry"),
        q("kind", "地図でたしかめたのは、どんな地形？", info["kind"], kinds,
          f"{info['land']}は{info['kind']}です。", "map"),
        q("chain", "地図で見た産業につながる順番は？ 気候・土地のようすから考えよう。",
          f"{info['climate']} → {info['use']} → {info['industry']}",
          [f"{info['climate']} → {wrong_use} → {info['industry']}",
           f"{wrong_site} → {info['use']} → {info['industry']}"],
          info["link"], "reasoning", reasoning=True),
        q("region", "このピースをはめたのは日本のどの地方？", region_label,
          [label for code, label in REGION_READINGS.items() if code != region][:2],
          f"{info['name']}は「{region_label}」のコースで出会えます。", "map"),
        q("use", "この地域では、土地や水をどう使っている？", info["use"], choices("use"),
          info["link"], "reasoning"),
        q("name", "探検した都道府県の名前は？", f"{info['name']}（{info['reading']}）",
          [f"{name}（{next(x['reading'] for x in PREFECTURE_INFO.values() if x['name']==name)}）" for name in choices("name")],
          f"探検したのは{info['name']}です。", "capital"),
        q("evidence", "別の場所でも、この産業が広がる理由を調べるなら？",
          "場所を地図で見て、気候や土地・水の使い方を比べる",
          ["地名の字数だけを数える", "県庁までの道の本数だけを調べる"],
          "産業と地形・気候・土地の使い方を比べると、場所によって成り立つ理由を考えられます。", "reasoning", reasoning=True),
    ]


VERIFIED_MAP_DATA = (
    "eNp8veuurkd1Lngv/m1Zb52rcg1VN5CtqBXtjXZQq5NWOt1/okisBQQfMMbggAET42AbjDHYOARz9MVMz7W8fuUW+q1xfL75"
    "rWnJWhqzXF+9o8a5Ro2q+udnjvDMX/3zM//3P/7D//p//+c/ffkf/v7/+Nt//NLfPvNXz6wSx3PHs+Goz7VZYn1unHB5Lp9w"
    "ea4B3KlPPeFMfdpzgeB6wv2544QTwY36xOcCtZcTPp7LBMdZwngunfDYvw1N+py/DfW5aH0K4dOoPRB8fv2ED/pt2e3nCHvM"
    "vHHeo51w2t/aXzzhKPDGJzw3CB4EV+rP7Y3G3/3Pkak9PTs6gfWc7mgC1mcHTfxEKW4wOXgQePYt9sXByJ7DPzvS/llIu0Pa"
    "PzunH6XDSRUCE4E0QiYw7XE3GBiHTtQcGyxE8GN3YNoHwewE2+5wENj3LA5iWnl2DAIr0ZFoESvxMhG/B82/0tAmB399CkXb"
    "n6z09b5xImKcYN7g/mXbnySGRSIRg41pyK1F8e8baQXDBgP1rRvknw1vtQ8LkSsNljfI6LcNFpnVUMGN2lqwbxCOMTGqfCJo"
    "X/3aXz/zLCrH//zyP335S//PM3/1P565ff6dR7/93ePX/nB2+OyTDx79/AeP/vOd/effnD/40t/+n7vTPz/z93/7f33pVKbb"
    "t3/25Ee/uP3oo//+0/M3X/3mzcNPb776/ZuH7988fPfm4e9uvvrD//7TC//9pzceff+D2998/N9/+vdzzFML/9eX//5/nz++"
    "efDmzYOv3Tz40c2Dt28efO/m4Xf3KA9+Se2/u3nw0s2Df7158P2bB3/gUW4ePLx58G83D35z8+AnNw9e5eH+7ktf/t9/90/P"
    "/FWMI5wI/sOX//7843/kcurFSZ/8XEl/8y/PGr6PPnrz8xd+feJyB5Hnbx6+wKPCkC3BiKmeQnuKUb075O3z791++EcmgcC/"
    "/ubtT98/cb78yMMX92T2vzpVb/ntzYPX+Qf68dAizufUqdSfzaf6/M2/nIz4xy//f1/6xwtOPH7z48cvvXf7ux9vvv7tP/3d"
    "tnQ5b83vWzJy3pLct6DmvGX2BMfKJCTbxJw9xMxtMdntbKrOPnlLex+7OW/rN05CnL+M24CFuAc8lfjsfVqAvHJKW+zyqdA5"
    "xS24CpLyH+cP2Rpt85AjW6nTXhCcGD77pN1+DrgHT9sqn/DuE6n9HGxl0vttWdPU/sdGIDQac+z+oYmVPcdM24KOE6W5wbTB"
    "c9KJLNhpPlcucZOFiFXOL2+wrVwjG4Nz9jWKyi2Y8fmRQZQIz4Xlk9j0bDTRk2Tn2GlTv+3u52cKfWY5I6YT+ZxAFfeRaALs"
    "GjZ+5xcIqXOMQ1A9WzenzjHq2Zo31n1/L5Gh4BmSHUi7tW4sToYcc4MH2ejze1syNvHqBOKdYxzmTjZ8sJs527ecnKOcvElk"
    "kfNmq3J4M3v7mG30T3pUokcm5hVxtRu/TWCm6gmyMaVWNtpxOlwmYHLOt7IcnwOeU68bPLlUNt1ZRktjSqYFYjFBpNYmFNHs"
    "pEPZPrwTfV1Y5uZBIXiPrQPO/fGxwUC4JrbVArb9RZs6tZJVPkUyHyJkc4PEmN23sccMc4PEjbBAxCfoGMkhjTxIDgc5YPpe"
    "2x5vTCYpefblekoqe4jK1i20g6hbxnaax2ZF5KhkRxY58rQzCX5Sf73BJtpr+kKqQ1p0jpyp70ETJKU/ZAT+GY1AMrPJbOoy"
    "t+g1YlAnka1KDvJtkQzUIKGJJEBmORYI0wQjtsBwTbAQy3Q3Tack4U1kOKeeSTcOImrZEyM1MVl3Uh9E6r7Bs28mLu8wS8BI"
    "TGxCxzqBviSmfcvPVlayx4OMw2GGJ+/pnuJ4qCh1UShSkbFcx13dt3AQk7Pwqm4wuEoebn/ZQJv6qq0m61hILqcbyuWS5kKX"
    "aM7tYs5hz8JVZoIJI4Vte6LHdN0lWaQfnrMzsVwgDxPMEkld2LJxTNeatYWYWBZInsP+yCCzNUgPihmRY7fXwCFXU0Pe9shG"
    "8OnOkoxqViqrfV2uu0SjtsFM1CA1iEQNVe66sdjCQPPre348awaptQrljJHTLdPyDtOJtdyak2HPG9xyTE6KVEpBxkzxzfRh"
    "wpfFnxSKfRtpsFkg0j4K36Pzn+UqCv/NGdQJ+klYmNWJzBqmJVvp6WQl3jWxGIVE7xBZYfs6XWxo3ODyNoRqzESdx6HzENVk"
    "s8y2cblS0DyKuCxD0qnGUnXsD7fp6rrcJE33rTRuJ7M2XQVV0og8NbCclOXTnC64yxkz3UvQCEGsbBUm5gXWeYJjXWD5QeLz"
    "cu9MduwQq2AknK7Iy6OS6XHQcudB9nGIHzFz5DQ+vDVON13LhYno1lyuukhbjdx6UGsVGpuQLg+BMoRDYNEhMEvLHdt0EVtA"
    "lQn2YbkaTzeAZG2ih4dBsQvcgXmSnatseNwGddUbmrVNlUZIPkJQXqsxmh5rukazR40q8yoMLhdxOXOnG/flMez0yHF5vDMt"
    "Ji0+bpxuuJZHMNOjneVGY7oKQuh2QOjGc64+5yJzNlc53XwuDx2mm5LljplkMClHu2Fh7HLNa9OVcLnoTnf4y0OS6Wq83DxM"
    "j5aXM3w6E5cL9PTgZbljnx6VLjcE00myPHL0IDIvj80vwnSnKlA4+tICOJpdLvt0g7bcZUwPcvx7cbrgLlfMKYqpOnoo95XY"
    "Lq3ZLSnMLk+P96+WFRbYG3Onh5PLhX+6GwAPVGBpUp+B9fK53C2dPOm4WKy//d7tW1er5G1LG1EwbwK1Rs58x9CNVnt5u6VG"
    "Bv1csp0dgoXChRwFmYkyJJTvG4wONgmyCwf1W1RKFCM+nt1MoxjgtL9R4roTpCCh7Ai205RpZVmCRJR5j8CB5rFH6NR6dqAg"
    "/QwoT995SFDTn21klDZJNsizqBtMFGDnPS6vxssG2TAS6kUMY6UoK+3Q/QQPkqRzQqQ9JFSFA0ppPSiwSvo1/fDa9A3PtiSk"
    "bhsMFCKcEppk8nWDB7mkTKiTAaNZDFkmFFaZrX+lipiEjRk7ta5IKr7TmSXCU0hYbfKkRsf+RJn+YVqhn5w/hGZlgwfJQ9zy"
    "0KeLBjnLE8ksczs2mKa0JkmknH0pqsw7Ej7BIEv1HWU6JQfF7mEztok3PUFemRhbdqav8Jpg25Y2JHERiPPkFeoeLJP3TyQl"
    "y39GI+QNZmLAKTCE7wnGzYAh06wk1XkHcVXTQYz6dMWRKJhJnbf0lSHxwylnlBQ4wbxJ0sk2pf21qrYpi91M+8Od7Ca16lJd"
    "hCCx0FaKVgt9QpbOhRMWG/VC4VHa+eFCKxuTs+l8I8zGnhCvkBOBRPVB8ksrJpZqskyncCXzS1U1tm9SZ9FYFs/NJxUjlSjX"
    "luMSM7IlTLM9i0riaQyYrheShKuUhDC2SCxXOXoksY9CSSYfJUOKUDIlpk6cPk2VM20lKRlkuclcJTKvfauIrjIq+Ym83UAl"
    "SprITbc7S4RrWLzMqmfKMN0S6IwPMXhjg+y1T7tTxR+MDWZSXjVXpsdKh+CYaeRwtjbLgtRmuZHTrpuJL0T1yjIZaeVB5Es6"
    "i0p8q2xeK9HhJHWWr40NHsst13Rjvlw8JUZgvTDDP92CEw6VlGE6OstFbjoDJHXYWDf3CI3lN7FwJYoEk8rZDm9qIXy3DtVs"
    "1qhyWleFi2aR1Zao6hHNwlaRppRkq9EZ32O68spKqVBiRk1bUolKsjog4eIVI5NPfD5TkvlWJCtDYFrOQmptG4zLfECczizt"
    "W6Vv3+Cx3OtNJx+l95LavmZ2h2LqwpGSEJUtAX94mngOtQ9ZOMSisVxFXDerZOTZnpmHJKlu4pJMwJepXp/eQWfB0ax6J9KA"
    "KvqWgzhs4tBQiVJmLTdt09V/uamYTpLlbJluBmXFyfJrjHVr31yzGF82bdNFbrnQTneLmnehENeMgmts8aAsLo+CpkdXy9nt"
    "stPdnlWXPtbutB1gcl/IssOOSr+WLfcjwZ7GRmq5OKMqqEcNZ4ib1oEkKkqoZsKlGQ+1O1V8Ydor/ZMLY1q8w7akKw7NbEne"
    "n6i8iaBObYnIBZEHAuvyUGI6C5eptNGs0Qjq8iUqZu9vxnF60CBrtJplhUVgcap3pzpTsqmkHuzGmcfJ/XFwf5xUCyPj25ab"
    "tulOzQPD6jRLy93B9BhxeegzXQiWK870cGZ5PDldyZar9HQnrJari29hoi53gNMCOA7oOdqeHtsTdaL4i3zwoqL714Jzk+0O"
    "G3Onepd1lFgjNUzKoSocShusy0G3Z2U5u6cLl2RySsXAO7qcGR2CRIMEZm+Ny9lNc8setRE3+/QAbrnqTY+rlwcC00388jXO"
    "dPPqPGbfzeq0fJVEVoMcVVju3Ke7L9eLPI2x7CEHrcmmKXpZ7tz1a0M4xE5iOgOWh+PTjYJ7suL0zcsDomkBZ1m+CvVlyXDv"
    "H91nJY9Ti4/AW1LZeRFVznSNMz04dalOTofofcd0l7R8xTqdUMvD/OkuaflyZ7oQLA/zpwfTy9V/+tJouYpMN9AerYAt4W28"
    "wy3t0OhKzdV0xfEIpLsXaW7Xi3M+u5ceHiv35UuC6SHVXZop3yzImR6qLRej6cG0a1Zxzcq+hkwec92JQBS8yJGcP+BsR/ib"
    "f/mbf3n2mSPeUzKVd4L/2TBIZgWmVd2xQ4nA25LHtsWBinLyLjwiuBAcTph2gA5K+IwdSaYxpD0JHI9te9POIVN7PeEm7eWE"
    "NxUc5t/2Ey4CZ4IzwcHgLu0H4dOtvdH4VPJF1UN7TO6TCe7Wh/bxqb5mtzeCd3/aXqQKmw0HokMj+KD2eMJJaNUJLtS+8aed"
    "Xark2XCgb+1xqDyLMoIKE26dtlkou77hrHPpVG/Ac+xNcB4EV+HFhgN9i/skwicRvPHcNlbbM/WhkjjKEm44Erz7FIIzjanz"
    "PefSeV6FcGMZ4Hbayab9R4X5W0ngZDB/KxNtE7UzbXeWbOOQCU4AB8J5/zYQ3Gkuh8w9Ecy/7danEk0OwpN+S2UEaVC5Hu34"
    "bJh/exD9G/02Gy+i8GgQXIl3jE8h/h5Kq5GoPZEMZJkjy0mhMYfJTyBes0wSnqMKHEn2ksx9604gmPWL21kfo9AQ9PT++q4/"
    "vX77wsu3nzw8Ozz543cev/kxw7e///j2dz/e8FMLvX7z3qM3fn770Ud3Cqe+dvPwlZsHL++6rIffxfKlGjMUT21ZY6LFflGP"
    "9darj//t1ethX6FhP9yVYA+/dvPgLzDySQesizrdyUmt08QXHPfJD7/12ScvUs3Z849//qtzVgTfqch68GsqL3vp5sGnWlL2"
    "PBWffUB1aW9p4wsXRWEDPr+rNSobpX5PYZZQ7iLlvOVsy18jPdnhS+hV9HzDhWRuh0uhZ5ItkktavgFM7adMdNYZsgtb0whO"
    "BHP7Kfc9kD6QzaVl1V25r6QPg+BIMOPQCeZvCc5L9SE4bltn1uZzJt1uZpt24Lbhajo/BK40TgW9yiLfrnttwreW4MZ2agSx"
    "XweNP2he/N1McFo6TpL+jXVmQR+1HRQ0brtjdlnsUZX5ym+n4xytfyObYr+l/lH8JeCw1AaxraxiB8cCHNR2U8AANJxAwwU0"
    "VJmhMg61j0VsH38rL+gznYZ7HLY75Kt6UX+2gLYT5rLUl2Sxs8JrGmeoLxSfUYk+tE3N/lLgIrLndtbkcAFNJnwL6Mb+SfzN"
    "Uj9BPrUX8btMh2jzMhwW4DCBVoR/Mh9pNFmgLxNkbKkv1P7JvmsyMwE3kPMI8hMW0HwCDRfMhdrDPeObfHqfCbg9gxb4lIBA"
    "puXCAN++887t1995/JVf3tkTC+rsI1XzNFG0fDRh0Nl+dBGAM1Q/hgYTZ59qQrL7BxGSbatF8Khokvvvqp9IDKUl4K5zFaOR"
    "g/720MJErq8ISfDZBYtZcDjbDw3sdmCqhN3fzWZ8YF6EpxJ59+dg5YyxQ7BAZ8PVxm+mjBvm9rAA5wm40ThNlG7PMdi8bO5E"
    "h6zjHEPmuMdxJd2/jdZutKL+Wed1uBGA39I4FdqNdz7HpbSiMi+D04LfTvjtAtpOoOHZniVIDTQOB7V9gQxMoOECnk6QDZpX"
    "ALlKhr8aB5aHAPgnCdZBBpbzNAJ/jwXyPGHMBbwgvhh/7bcN6FMXyN4EGYP+A77bFvBoAq+Xy1ieIDMLZGaCDBA9u+Lp+riA"
    "5vRddkyN+jfo32FewmvAk8eR306g7QJeTJC9q3bjl9uECTyF+SbQr2z6yHbDbMgCXZswlys6+LwuxzlsHJRbg3FFfFqHIcNH"
    "WRKn+5bEYS91YqKEGGl9TLQ5EfZSZ8OVZsdwIDgQPEibOsFdNDQmShoee699w2pRFe7Un5JZ+/wQwDwma1bRMXcRP/XJook6"
    "zpbYmChhcuzkYMyHLOMrwYngQn0S9fFxknyrEtxo7sP6VOm/24ssRfa8dFmSCG4AJ1rG7N9GSRM0ggP12XAQPDfOlMDatb/P"
    "xqi4neNH2pTieUWdL8NduLzhJJZn/zYQ3Rq1D4IHtbP0VoKZd9xfre7GIYrH2XAmeFj/LL+NBnfxOCfdIqVCqEZ2w0082oaT"
    "1EHv/oEOUyRqHwQXxTNQikTGJ3mIlBwKhH+ipFJoRPMgpfxJ6RkKtVO6mk6bbfo7rJ6xE1wIZj5GqeUVnoZKY5LHJMspMiBw"
    "k/Zq8l9FZrKNyf2LtAfxyLu9Ed06fYsjgWrfNV27d1n7+Ysf3f7uj7KU/eb39+rvC5ayL7x031L23aulbDxSBxuxz8edRDjJ"
    "ni5Kix795PtPfvYdPgf05CfP77X005acr9B5n++ea1pe2dKS8wd7Ebq/fr3ePBfSFb9+WouTRHv/suHXP/vDa5+/+sL1pF67"
    "efg8HaP63p31eSp4vIh20LbS53jPMvbJj97fqYLLKHFXZZ5ySLLE9icm0bVBcCOdity+ACa7dxC8PU6CcRLJdhLLv2WePLV9"
    "qy1ONeq37LcUgXT7bpE+bYk9jBy1kqxGjQB9fJJzaU+C/yDbEgjuC3Am/BPBGmlofxtzwbcmzGXBb2kcplsh/Ivhn8km6HwZ"
    "hzBh7kvtHqdl7bcSETkdiuLvMLVXo3ORb2nEou02dxo/wTgRxk/6XZ+L+jWZl/EO+Mj8SjB+tvHvazecJ+C8gFYTZOAL2o3X"
    "E2QDI4F9MpenXi7XS2xa7iyWyJ2HIWI9CG4EN4K7un+DN/mo5N3gYSQLMk4nmAOmQjrfyBVlgru6pUxlZA6rucy0bcdmdJeI"
    "UfvZp1CpLC0SYmSXAKyy7/bpfcLSMCUI/pldi+LGbpjDnThk8bDxKbI4GQQzPidcDsGzETxksRRjkXltNasSHEcKTfi7e0ym"
    "if126pjcTjinLvSMZNWa4s8hjo+5gFY6Th7CF/mWBOUxR5nXoLkPNQEpCf03fyvNS+FK7VsGsvDuxCFQkB1IpQNlcxmHEAX/"
    "jWf28TP3J3om2rkUHIrgGUgegoYsuckcD4Kz0bbJwq8S3BfwXeWT1Yn75CRzj4TPYbKqC0hWIV5gH0S3MoG/ZO4b8SJAaMu8"
    "2PTkUMDwBxoOlaWg+GeCh84xdKCJLpiFPkt/W4TmwhedVyyCP8tbWyqfVcx6JLgs0JcpcyxJxg9Ek6h6mrPwWvgLvK7aP6mO"
    "D9KjqHwJTXRH5rhkCRGSyORB8pOW41Z1vrkKv4aGxaKPQxaQDWRM5M10JImOJ6JhXC6H3WQyCZ1Z3jLI3gD+sq3jZUYHm3BM"
    "h8sCPQKdagt4PYEm9t1D+HUQzHROTNvpvK4qn0ltmugp2NhkYf0h32U5N73ISXSQw9xu82piA5lueQINjV+a6BF9B3moE3Be"
    "LsPZ/EKX9kE4pDv4GE9hWeL0CSKHDFdJSG3eFeO7ume25wlse13A6+m/zeoLrvWU9UWWmqbjC2Rpgm6afDaRB7FFy/1InsC7"
    "BTo1wR5e2Tq0b0HDArdRC+z5BBsF8uxL8SpyftC8yoQ5LvAvE/yp+cThvnvXUphdqqIXIksLeDFBx4EOQfUlRbHtPMdidlj1"
    "gpfxbQIOZuez0EFsHdhVtIdm52Nz3xq727egPp1h06MM9io30XfxBfbdLP5F/NeEeGCBTZugO2A3CuDj9pnTCmarl+umLSdS"
    "u4hhKsRRjGcnnTqm61q8449M5pfbHPe5h/iRSDpocV1U+ottgRhvLLDVE74F+hhAHxPoddX+KYi9Yj9ifEmH60UYMq+DYPan"
    "Ekcp32MFuQU/kqrYK+5j/jc29/tZE+Ls+1zfk+OfkuAvOgX6ZfIchvTvhqfFPxALdcCnAf7d/EgSfanAx6fT03wH0K0Bnsno"
    "rDGnxBgQb+QF8aTp9RA571fziuC/AshPhFg0gt1IC3g9Id4Ge5XA/2bwpywPneCxAJ4g8wtsC8TwecHcJ8jGAl8zQeYXzH2C"
    "LVpuE9qENcsCmzDBRoG/i6CP6X6+c3qO4w2PPSDew3iggX0I4MfjlR0QWVoQo0741oLYZsL6YoHuQ3yC8WEAfYkQvxWIMyvI"
    "TwT5SUDPDvb26fawgB3oLuehQ5xwGb/li8T3+dXEy9Mkie98by0YedJWZXEeCA6aCG68jUSWpzGGRGE+BXQQ5bmu8yDLwwem"
    "DsKq8YKfKNCojmEQFxrvu1PyqAWCG43JtTOUUKCKeK7bcngQzHVelWDez+Y+WeHKdWS0gq5cR0ar7Nqlbothruc6caATANpe"
    "rZYnVq7zouQvnbfg2p9Ys9SgJYB3exI8q7VTQp8qqRUuUhPH4xSiQ5bxNz2jfFfozNWxVH8Xud6XecFVqAI3SfR365Ol3RIl"
    "laMghrtsEVWCi8FDkn1Z6CZJ9jpkE6Ia3IQXnMiLBlMSp0VJ3DeSgUDfrSZLlABqTdpF9u5NBH/2xx/cvvKhJIK//fLtK98T"
    "+DfvPfrNn+5LCn/+2m8ff+slyt6+cfv8849f+/CpF1Z97+bBi5ZOpdSttfwbtfA9VS/dPPgpFRJd31MVWoFs8hbAwFqQLwqY"
    "bv/y8TmRzz55/jql+/OdRH7wo/NzNw9ev3n4jf31u0VSLVxcHnXaSg5aj4urqx6/+ymXSN1++MqTV16l2d/NV7908/ArNw9f"
    "hvqo79L8/mvfmCUZ7It8dax4a9beUay0ho75vgIpZtKdzDJlAFuUveTMRmCp4nBxaBWFHYsLUbdBGLpLtOHlRuCQQk5S/LUV"
    "vJriJxHgPX6S8ZspMhWmiCJrwWmRdi7E29+qpHSD4N2/07e4oE8NV15qJINklg82aEsNYJCdMDF0C3CbgNuCuYOhO+i7ieAx"
    "AYcFOJhRDVSANRRnMrzR8FcFrxNovjYN2Xg2NVDtEPo0w9NoRfNKML5+Vx2H0kF4DeOXCd8i/gYx/sBrwr8J/WEuC3gN45Tl"
    "Rn5MkIHFRcfqOIyGC3g6HQfmezR8gtENZG8Cr4kOzfhrvF4gSxNovoBWE367QCYn0HwBLybMZQGvJ9BqgU7pDkGLMt9o8zXZ"
    "XiCrE3h3kTE/XQX76nz3yr3bbz9/vXG0/c0hm94MZ1XjUmXD+USlNFEbgVVt+MgOR6t88pOjTD6AwpswRX2PfEtKJCIfz+eN"
    "Dj6MwyulGiR72wlORNZMWb+kYlF05RNoTMtQ8BGXIxOeutneaXwW6yyZxD0OZxKjqj2f/ubN8EL1elRnHgvHN6TqhWshtX0Q"
    "bgwfNGahrCurykHjjAn0JFE4bEz7rYr+nhfMUcs0iA4T6LMkzigQ5xXNBhalCUeldNhKcePYhTau6WCKxGp0yljq/PmAGIs+"
    "nwtx+qiIF1Vpzv4XVfWiJiNJO5eckFxJWYriQ2pQNAY9CG42fhI6CN+NbpniuSH04fZs87IxF/BxAq2Mp1HOGsjcjf6H0Efm"
    "aPQJ0p/5FRfI7XQ5byarHO/amEtpe4jLHCInQKsJfRbXmUc+kcXmmw7mwNwnzJ36Z+CX8G6BLE2QASkTcx0UfSR8ItGkGR+j"
    "bO6JHk347YI+E/RrgYxp3MwHBH0uE3BWV8SnAU1/ywKdmkDbBfo7XWbichlm/GUuoEcFbBSvcjvo1yA4gw0pgI+ZYD6v6jjf"
    "2x/mPkGGTa5gvWR2IIEdEJsAtmhMkOEFsjRhzCu+OB9N1ybIGNjqBvJsm+1mY4PpL8qzyy3YELAn7c6mLo+Y9MBTuWeRuwc4"
    "JNUvBoaqlzbMaW0zEqmIIBwEN4OrLOg0taIwbcOxT9+3GKnxSMN9d9Z4NUklljiBNHzxKH1oJzsfcmip0ZZlVgHMHH9S/JOD"
    "KLqmznb/KOkjPgi1YT44xf0POZiyxw8afyaOnZLgkOWQE6ezNszprKKLZfstz6XQopuLTYIUf3N1Gh944Eq4DR+ydcjF65yW"
    "54J4rn7jA0/eHpXOVCgv9O9cIVeooJz78OGkJpVGRQruN0+5KDwQXKUgm7fJuECfq9k23AmOUhTO1VQbzwJwltQoF3zvVFuX"
    "wwy8RbLjz6T9B1fO0cEJjvkTGzCmORtRUnrGgfklMlmliot5LXJ77wL50c9/seuf7lkIf/bJg+vrkX9z8+BXtPC8c0NyCLlg"
    "jfmJfqZk1FEv1pk/+PPtGx9er2S/TwvL169Wr+FI+U7NU+MThBc1T4/e+OX1mH+kdfGdaqcWEM0d3cr+fLq32ulrj1947/rQ"
    "ziEVbCq3hQwPp9QoWdR122jIIYqta0MOjXEalg8zcIUfH0jY2xwRYD1AwilWGH/pOFHWL4H0dNDBgEJpUj5gx+MHWu8c1EcP"
    "HpDOGs6HHAjhlHiSAwlc9bhh3YLZ89ItD9EvKvNIXbfe9ne1qqlSe5VSAeiz4FumIwcdtEhSGRkIfy3/2N9qUvUoekdbyftA"
    "YZdykQ0ngrMcyNFxjCbUnqm9TuizXB+D6WayAxtq37is4hB6Cs2n05YP5AjfwV5lOTi00/hZDjjxlo3ahCR84a3qbvPtcjAp"
    "yZYcH4bhLfUtJ7yFOuTAj9KH7MDm3RKcxZ7oHJMcFOHqWD5AsuFK9Iyydbj5xVVrVWWYyk5gzOU8ihN4IQdyFM8sctgWzEVt"
    "6a52te/ygVTDQemc9JAlw3EBbUHX9FDcTrMXOcy24UTtjWHVI9q64kM+NPcJNDE56XLAhqt47bs2Dqf0sxzEInhCnwWyNIHX"
    "pteH4Ck6qHqdgh0Y23ABOhfQi7j4AKvSs7k8uCwB3eoCe6X0ofIh4DXxnbdm+ADVAXagq1w5TSbweoEsmd6xnpqOq75HPthm"
    "8ATbstQGDpFzke0v+K7ZhAm6s0BnJ9jSBbZrgm1Zbnv7BByIzkW2yPnAm9LZaDhFxlIR/ibZogVeg7yVCbK3QEcm2Cizz0Xw"
    "Fx0EO3NM8EegL2hPGP8G+MtcwC4VkLcM8nNMl8mxQDYm2HY5kCny7zq4+BC2+jizXQt80wSbv0BnJ+jsch9UwR+xfWO56hNo"
    "vsAXTLAtC3gkh1qVX/e0uwxPsAngTxPY/wh+JGGMt8BWTKAV4D/AL/QFMjaBhgvihwkxANiNAfzqC2ydyk/Ww8Md5isyBnRG"
    "+Sx37BXKs8UqELd0kLcBdqnfiRMMxgOKmzocwsfLTYqPPv7sjz+9E4o1UoOD7klotHyip3pSI/U+qpiqRn0OuWdgtwcNj45K"
    "YpG9nZcxB4uFwcTmPU4WNejUv9M0EsGNQh/G51DTdujyo3AfzZMcTe7B4N8eJLKCz4TxNXV7FEndBoKbruX5t46bsv/Ish2y"
    "4SHp8kQwbxtEpRWnng8+V3oIDQfNJTBtNdd3DMll8ThhwW/lbo0Nx+W0zUTnYO1F2vUeiT1+WLIHfDTJxWWjodFNw4WDw7gi"
    "dA7qlo7qubuj+jaP8JdUS+hzGH0khBI+VuGFnm/29mbtQ+Sh6zKPx/e5kJkYRjdSde7P2xIHVWzw/vcxZLtIaKvqehRZEheV"
    "Q8dtwtwXyICmFQgf2aI4hqTv5VuaWzuq3J0yhJ7AU821Hur2utG/iTzzOM53G3NBnwk0XDAXNX9HEXMfYL6H0Efc21HsXgSi"
    "4QJZIrPeRK4k33g0yT2KLC3gxQQ7sEBmJsjkAv2doAsLZG8CTRboyARbpNs8B+cSGbcuci601fqGo3vOlufFqZ+jSs6tmJ6q"
    "DFju+ii+jXfwErQKblXrCQ69h6CSzPcJurBAZnSbUOSHUjbHkO2rg23IAp2aIAPL52LbVIcuzxrwC/VxgL0yu+o6QvNivnOO"
    "XeAJc9dcLr9b5Lq2+C4UlX/ThQW0nWArFvBogiwtmPsEW7pA9yfY+QW2ZYIuL7CNE3zNAh5N4DXITwF62jLS6CY8XeBHJtBk"
    "ga5N0DXNaRvfM+iRyCTIZ10gGxN+C3Y+gT/Nuv1p8iOytECGJ/ggdP+nFmUW4VIkOVvvTc5iFQ4FE7XJwiZRhUpWq1IhmVi7"
    "JPsGwbxw4nEsUVgLwFmC5k7w0AV51dtNuM+hC4nKwQ23J09W1iQ4ZIKz4RxlU/8geFghQpKE7EHjh6uKIqw04gqkhJVJ9yf+"
    "fvzRo5/8Xqph3n7v8fvv3JcEfPTGU+pOvklFLXfv+Rk9X3IxVUqxt4tyls/f+fT223+5ffeP18O+T3fwPLx58I6dibw8fHmR"
    "YYzPlXPK28WEi/t+Pt6P1nH5zqPvfUjA3dqdt6RWZlevfE3rdd6gLOR3taDn8kW5VC+nNjhF3ts9WcNHb3zl6nDYRvlkZKdM"
    "MK9I6Jp3badsUKuyhXn2acR4OkAjwlr0Gq9CW7nV4CZXWfHWeFS3RxcZOhx1RW7w0C26NmSbM2joTNd1bpi307JmbmoUoS+0"
    "TdVN0KnaolEFR6bsYEtyEI2jfq4sODTqp6oKwEFD86LhtVVhdC3NG0TDrNUoBrNrCQQHa+/itrPRpyt9FOfS3J2XJuFLp22z"
    "oHOU9iHb3pa9oDIF+RZv/fJqmLfWONSoep0LK2clc5mI/oeGxfLbKFuVZ5/GW1a069J0Oy1SqNF1G4/DDrr7EORkAv11LrTd"
    "KHSgu18lLKtNrn5j3CyTV5vwIhPMIZfA1N6gz2CDu+4aRzaI1YwsZ5KMDpqhrFVkY2gljvN3wRwptKoEF5XD4lfdEb80g1Kr"
    "ZzTlWyTz1a8DUkNfZS5lAT4T+hAvbMuz8dZyEL7vCpohvCsEH4TzQUV8zKODyhj5OqNAOts13ORSDLpWiLfwxXkUzqZzZRAv"
    "J7gCiGjFIWYjo29wUnzEsZFc0R2lkrGouiypRnOT+Qm2ZYke9QR2KRFtjVYT5EezLK27DrYmeic2YYIcLtkZaLwsPKSEk+km"
    "c6T2zH1MfwfoY5fs3bVzDZo1p2toQWdJxrh0tOhyvTXJOjPv+gSealhjdkl01vDka9asPHmB7ZXrvDYcFvBign4t0McJOGtY"
    "SVcP89VtvAXuc68T5H/xtYb0Lc2SFl3esI+Ici3Vxr8v0AXQEcu+0/WywlO+Nk1sdZRsDVfnxeV9ouqsXVMmMjyBd8Z3pZvQ"
    "cIF/IV/DpRJR+VI5q2Sybfzqbv9bFznk9jGhzwIdpO9GgrP6Uw6k3HYRPlwuEEjfu5Y4uK0jPna1D05b3T0QOpsvmCJ7ha+n"
    "C1L6ECbY8wW+kvwmH0RmXyA2h/CJBAfNwjbOFrNvbbLbJjya7nODLl9rguCV7ZLhpn6Z8Wwkh3SxO8QGZn+y0JNtXQG7lMAu"
    "WdZZ/GDTgHWBv1N+se8z3I4J8QbQP+uuXW2y+9E1OPY5LtAFtedm3zjW6hNkfrlPTxN0cIH/nRCbLY8N8oQYY0HsMUGGF9j8"
    "CboJ8224YFiA8wTfscDG6u5ca7IcFVsxwadAHNghDnR/XWAhRH5EeEfpJPc1C2QbxmE/Us2eKK8TyMmYIDMLYjyNJSTeszhE"
    "Y9rK6SSOA9m+BZl7AHvYwS/UBTI8QddA3xPMNy7wBRO+tcAWTbAJ4N8zyH8y+5lErtiHdk0TtyZxrOjsct9hKePGct58UWdw"
    "W6D7E+JD4m/SBbD7+gU2CuK0vCCWnhB3gZ5G4CPPN4O/TuaXbY4wX6O/xS3D+GVzgXnVBfEh2GGOf8RWT/AdC3R/wtwXyMwE"
    "mQT7kGD8CPQf4Mf7Al6o/NCTTuALJsSEV3YV7Q/GkxjrBq3K9zXOAl2YEHssiCUm+PoFsdMEnV1gSyesTRb4aIhX+wIfOiGW"
    "WxBvT/AFQE/0mwHsWAD/Yv7O4oeg9HTfBH7qADucYZ2Vruy2wFdxssDPXCYKQqKl9hEvEhG/ffvuVhKXTJLvaRnikiz61qlP"
    "0zhe4CLt0of8N/vsRH49aal1i1K+fVD/KqXB+i1e+yWR40DjHKonLYuNY9y6rl1lHF6rRNGloN+qSX6bVSakP+mDtQf67lD7"
    "azgk+y3LgdFnwXcn0IRw0BLXDXeNv5kO7G+YPpXSkI1jO9Yr/W2j9kj4bzzZZvF3k5QA5yk4cwmwz2UqrXhtnCR5xvgMlVeB"
    "SQ853qpBxhd4Ks6H8EVLlRXuwvcopbjAo+W/5flWlWPny/Q55gWyNEE2FsjABBoupWEWeZP1No3PCcVM43P8FBfwYsLcQd4S"
    "8N3l4RA6dC0tZ7geTgd6G0XnFUX2mKcB+NVgnI0/+x6ysy1K4rOYHnWRVaHtAppT+6H+3nk9QVaBPmMCrQjPDHgWwJNl8oD+"
    "A+QwA7/SF7ZXXfe6LsB8+4S5f8F3WebJP/lvF9BqAq8X6MiE39L4TeNa590CmbkjP/e3Z7NjZtMW8GIC767sA9ookckJvAA5"
    "KSAnGegTwG4cF9sFaqn3NXi0W9Du3S0gwvQg7y5Ugjl7Hq2dBKoHybYPgvV9iNiDlFdz/6H15V3PIg/yNFHLqznBy2XgHUrI"
    "e/LzP71I/0qwHTvrVfbAIsEB4GL9m5T6bhy6lIdzu5UGG8x9mpYPSzsJSO8y9/3bYe8WxKFl3YngoLsU9Hq11ByMQ0rMGrQH"
    "+y0Hh8Puk4/w7kLke7+5DJZ/yws3xoEXHZ1LwIrgbGUpvUlyg2nS5R2L2DmIoj1yvhufAzDmI90ZHukVHFlktWFvS2w4ayAn"
    "yQ0+OqnlaZnag8JN78w/NBnI5Uv9sPchIt8t77L315IdSMch2Y1IcJRMU+LHTzhqHzr5ZH1odTe8Xi4dWpOz+wRh0h4/CgPG"
    "CXO9EH/rEu722yQ1xoXgJltVG05Scyu/pdWmjE8E2vAhK1iFtwJo/yo4BHkAZOOpK4cNay0Z0eSv1Q3w7e+c3uYbzRtJAd+S"
    "3ojDAtMSmV9pacRhunxa+w83QwZngru6MSYowRuJLuHLRi6KKU9HMHPscCa4EszM2OMf8q0GMIcyVZnKZp1fdRGYJJrGjPzy"
    "AI0Z+dZ8Nv2jSOjA9EkaJvILA5z+51dUnIb37gM+fveV24//i/cBP/vTi08evMbwo7deffTi649f+8PeH/zRnz9/9yWGn/zk"
    "+c8//oo8DrJ/8sNH//nO479868k3vrk7PG0D8fFPv/3oP359vdn3Ie21/cQ24HAnsQfcbtsJmk2EU3Uuiv4ff+NnN1/9Lzq2"
    "/sajN//z9lcv3P72u9ebfb+hnb63aNfyTTq5Tjt9G4Gv0X2r3755+MKd/b5UEIF9oOrk+L5X8eIww+1Hv7/9+rduP3rKDbIv"
    "0w7pz+kTd2bXW8ETDaeQbWk6PVC57wTC658++uDdJz98/rrybcubptw6wVGWs0mqQSic7bp3zCmKpvvFPXlh4she+EjPl8uh"
    "lN6kgLUTbEXJnYutk1j6aB51SFp0G5EmFj0SHGS5maxaIBCenHZNiv/eSOF5SZqT+kz4rRa59mov72zPOaToPFmVVGIcdPtu"
    "aHqMdT/IcjxxZZ0YoGpVT/u3UdJLiv9wfIhuQmdKGYqBI29Ahs9oW6VIN5L+ZtlOSVJl1wTPsAA3rXoaXcavNOaY/q281Pg2"
    "WXYPGrNKWigd+nqJ0MT4FcSrszduUtW2pbBN/Va2yiuSTq0w7EM8fKaowQpM+YUmrmcYUSp8BNaKoxGk4FvGnDAvvWiAX63h"
    "g0w9+oUCvG0uUUySVEFS+2yOsGnl2Mh+CIdfOOED/72LzDAc9AKIEbwGYwRJVWaTvaR8ly07d8YiV8ZrqDkZXLBrY06nv74k"
    "s2XYKjZ7BV5E2cIaBJvMyzjR6SlyGOwFGHKoNt8iQUAnOOgBgKGHlwrBZcFvRUc2nBbYkwn6ssBWTJCBBXphulC8QFxeVaOU"
    "3vAtMqdzVh0UGhahs/B0gSxpBdQIfqBoNAlc5Fs2X9fZyC/AWFSbIdoNC+AJ9g3olqfDYYFeT8B5Ac2N/ow/VUDxi0wSrUex"
    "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"
    "1edpHnFMupf2hbBoj/B+sXPOmCe+PfaS76G0n5YX9KHqE+WNvEjXPek9tPlYcT3k6Laf75yUPvnWr/78zi8ezNNiFbluZCsZ"
    "7y5d2s0q81VLHHD1k3h7O7s5og5LypqybRe9lZDYgELV1IqduG5oLQkZN5P0d6sWVgoK0d7IU9qp3FkaKnVFb0tlL6gbmbNO"
    "z056sVRx06QgOL+YmtOECMr6rcJc0CpWc9MYY0cJeE4l4vbhgj/am5PAGe1UWaqtUfCcrKql/1bXVS2VerGU5nMTDAJPtHlq"
    "PNUca0AgdLXtB+OtfVtX0TczYbtST9UxVcf6XqXbv55yAadsSyWBB7qwr2V8vGCwwOlD97kI/5t4wNWQqnuHWeCvdguj6knf"
    "3qq9t7VtPKB8kg8+DwwCT3U6RtC6LcLVPjiMJpbgjQG6JDcvlF4dNyCXXFhF0u5mdMMxI9E8DuehxbYjWTvbj/L5gYHgqZtw"
    "tcw0Fz6pCXgrprYc/+nhfVG+WxrgKYt4cpPMivxmm6cmwpvT2sw4nefwzCYaLZIvWldd9Nt9eLsRn2fhz2iFmA+v2jbTbPuM"
    "yLJsJq8dg5vhv1CVxzOn9CeXx3LoW61SXV/nW1X4M9tt79F722RHth/gNoI/O83vt8Clnffg0kD3Lv2T+rvdspUO3RKWtRu2"
    "t2b91d+ebft8wEPY9C2ie3MzpeF4X1zfDk/4crWj6YFqWZDzom/J+Ga3Y+e323SF6rd0bi0PbgnPfqyFvCfSq65zFu1N++wR"
    "qpe6y5HrukU03SSbdh0APun4bRE8H/4sNL/TVPS835aW5NWdSbc73yr+K+l/n9OOW67fhq/3JNS48DlsPz17jZk1TpdM+io5"
    "HfuR09LPa8HZH4UfrDQJ7TUkj4rnQPo/+XrnqQ57YDZz3Pkz0f7orwK+3ymevQppoSqkpQBmxVty/NueFRbJ4Ka9Q+S0uJle"
    "z+2tmqHY1wZgjotkbZNusWMk+Mf3XLu2Ax1d9y7SmZvspUU2zCack61SaV2R9uVAdkVfhEOBv5PcNV+X20iLbK1NtFgka5vs"
    "okU6YROPLdI5m3iS+FP1RiR4AuF5kD7p3m82UlkkU8K3g/ZZ3wePblykS2k/DYv2Atrv2qK9j+zGvMiGdD0vIclH52/SFYt0"
    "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"
    "CYebaEp4DoS3sk47Sv9EJIp9dwB+24YvOgZsP7QWGY8yWZt4XubPiIoinhE4OyJvrjHVv1sglkp3y9B8tZPR6+BqES0EP4nk"
    "CLjaxJNOxy7yqFEFQejov90E2yLcbpLBRby0iWcWycimtS9ao+Pf+qf3B3jxz0WwbVr7IlnYxGPCbxVRU7TGRbTbxEtE97pJ"
    "phbBsGnORTptk65bpKNIb8xFOoTkqJI+yZt4ZhHPb+K9RbplE28swuEm3n7QJyTvd/Ry3UJ6Jj/oK2//BR8YbpsGgs0QIZHT"
    "CxcCUSsmSvmL2AcSJzVpTyS8i1qJSSW920H+9vXePWnUaV9jmicZjCi+J1RGUb7rqipqhSAxIq09ZUyFRCRpZ+Qmj1rtVamP"
    "Sk/anxAvmaTtmg1F+US6uyUDzTImOZzZDcqolVmlSGDUKoxXkR8fL1ykVXub7HRa5FCM+6gVrB7aRWCu3l/xW13jtB0QBQZF"
    "urX4+eUUZfgU4wl0kYNZHBHt7G3htCHwy2H/tC/OF+m+fJmlf0r7+m1Ff5IxE8UerV9oOvTQ1dGuPr7hwiFLu+HyARrG2xEX"
    "ERc/BofB2knaOqZJu6L4pPCvj5n0rQH4m2la7Z8RRSybScrl+y/tYfhUDSmXNoBBaapaVIocXniwZLLAlcoC2lnWldAe0u4m"
    "O0MvmrQ/4FCXpO27W592PSHtbHMeGXzZq+gHf3j9qx+qV9GrL3706fsfvFgU8bfvfPLNX8O751u/oT8fr1m+LfcqvyMHn3ef"
    "Ou8uW2JqpGW0/u+Vdfo+FPcnP3390ede/eKj5/sOvdf5g3zhe085PVoYfJVzo+kNiVdY6329lq++9ck//1xvjh6m/2fJ7PFt"
    "vypi96TBc1/X9ppVJteXslh95+tXdcl7Sxo0U0s3mpxv4xuR1ZGxSwVpu9XlOjS6fryMfdOPBf0VF6k25krWc8lkNJ14vmU7"
    "xOV0KTytB5cpcDbS1245HZiddwX+PnDRefhSdsrRvRbGJefDLP5uF8F50W/lu90sGPD6dfC95rH4aJpzXzBE1IKJWp1e9fgw"
    "a+lae/BaM1cbtWPkW8N2/WH55/s+7bZsjOzKY0JfZ9EdegLpm77lMAzg0HJenHUpzieKzF5zKq4Utx2XN1e7GjzdklUXn6eK"
    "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"
    "bjfx6iIZ30SjRWvfJIPCD9nHe3sRz5Ae6KTrBunPQXSZm2i9SLcQfjLxv663ET9bVWaSzUU43KTTFukE0huD+HA+4f/Mc79e"
    "xkOnfuxfbONfFbZA3vuQwO/98fXPHrfAojeechQqdjvcpN9v/4u+Qsmxt1TzW7iN0VrqYn2WiNvza0nJS6nFklD27KYasi5b"
    "LPU8cIM85FvVbKJS8e5/qeyM5+1LhDLUR5X+KWO69HeU7KL2ot/e+gssyEtUCmyrIt9t9hJw1nuDU5/VBZ48YKP1TTAT/JfK"
    "brDdosyj9t01f0D7gjNgjUPmn2bR5gnLOAje/MR1cCtwFvMVAcySsuLAJvPob6vAo/4kXWha1F9C5s9mbZdkNuYm2i2CeRPt"
    "nI6S6uCs/fZde/WZ23gjAZ/6MpHpu2MRDDK+m8/M4cNNayH8Z+cTYX2n3diEW4E/Ox+Gs66D801rF3ii0eXwnvDJMPwcGBbx"
    "8CbaLeKZTb9dxHubaLGIZ5wPG+Sr0TzJzhDFfHuawD/NjeXI2j44L4twtem3i2RnE02JLuOBn+/hHEYX0K5BVww7x5wxIo+B"
    "4ATMm2i0iEYEfyb+KYSfuUhXbNIJi761iSeFP4fzp+u3RTKyaS2Ef8VPdL5y2XTdmECvZC9S3p6LZOEv7nMnJlWfVwS43L+0"
    "F4vN6Plf/ABxbhffZrS12ExGkcKrXU7BwtSwkRRp6yY3b20rjDqkf1pZe9xxSFxDGm7wXe3m7e6Gpo2RCJfU/HCSkhq14luI"
    "O4IM2LCWv9wpmTNQ9A8oQPbhJh9LVksaQEcAFHzBPo9OOqz8Jf6HrdhuKqwdaDW38Z9RiuU/Pv3O5148Y7/z4+ez6k8kEcB7"
    "z6frWSs7Rt4O+EUPq3elTj75/jvPc374dJxO865syk1r6SXWfYaqT9//4M9/+OiNqUT/WrxyPnohlehMnUNrbkQrWnKsvXSw"
    "/vl7r77z4OqScGUlITRgTcn+kSoqm2ttC60EFaS2hV2nXTVz9OrrqicScd1VhfUztRWsiNoZqE4mdRlQLUpqRqC6VJynPwVU"
    "WdQaJf2pXQi2Qv1ha60nVAxL8VQdjFbVrct4rQDZ9iWiwYqIJys0XjbBL2sZtBavmujrqjJPscpvEPuOOg7B1zhQhXJuGiP4"
    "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"
    "dHVrV2GZklv0/by6ODldkxJpcIZ1Ca6dnbRWHaHWv3h/c2AmPFEP6yvPWm+42mqD9uLPXZ9wcljw7Gbdm1mUbJbMnfNq4fKB"
    "FbKZ87k1OJ/1aXB3nCo9lRfyTDjG7wd4UfBsNpyuzbxeA0+nY7VRfunc+wGLNZbxVDcb5sAfThOx9L3ulR+8i6hlU8wJ39TZ"
    "3rxO1gnrc93RVwbDM0zCH7Vszv59Ej7rpKfSuQlt4dxeJIckJ8ck+REaBnNKO93SJJpc+qTttO9pO9J7gpM8L5I91F2SCwLB"
    "rbg8GJ557vYq8h8Mt15o7pX0KOByKgieuEST3+pqeUj/YoeOLZMuqwHj+85o95ffZlvNurlQk3yrGz17gmzr0/Vwxbod0A22"
    "WihZtXrZFwFbLwxnXc323Jc+J4+NtMNlET0n6cIimyD9i+3soF+SVNmzXVhIfz0oddNH3TDr3HWXAVh3MW4rZF7NVmmnf5+g"
    "VU6Y72EHMf+W4jnsQgG2LkKnml2cQUfEcaf4qyMCY8pBb/OObI7qzmEXjtveLuCcD+gU7MyCfdNLyd1nbX3vk/RR8NGLnkEy"
    "rLXGhl1QbhkQ+fFLoh7t8mgRDd2uih3evCC+x0Wy53IoDoQtqybzcJC6PZlkK1yuGmw1ZGCRHZ4kMySHxeQ2ShLmpjnRX/Ul"
    "0XyhOyI/jfhymD0HrPpI/MLa1zGvwx2YrlNCtypwWmSHJ8mSradRkrS3fVjbtrRJuunrYPZaWgIvsqWTbKDri+qdr90LOgj8"
    "y3bAbt2ctIaafQCePvdFOjVB22z6WH2N9vX9ATz3viLDzujpqi7SwUm6v0iWJs1xka2bJNuLdHOS7i+a+6Q5LpKlSbRyfBLs"
    "8D4NOK8n6ewi2ZjEa5f/QfIvjqO91syty43sT52ky4v2ZpPWnUW2lNavSHrhfE8BfKm0LsOGrG3r9r5xYL5+Ib5lkviYJ/GU"
    "7NWgvUonO59J3wutO2kSzU2uVE+3zi5a3yetfTR+mWRbaB1PhGe+sc/Q/UUySet+oz3VMWl/Rd9NNK98I5++Lm/bO8lGLdof"
    "Ttr/3NgT3+NtWz1pz7xorSS5TffWHV5fXDZoXteOqQsdseSWe6+9nVGz96LoDuQO6DE2W84LYI0JPhAPr28JRoufl3eJNX8h"
    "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"
    "WblIgVGKUODDSsBljeMq6JOspJ7DQ54E1ooKB54HRnWFbJUW7HlylLXMCaVKu+EfE54kD1aaUp4QRpnErIHd2Z/3Rvm7HBC3"
    "VuUZ6WzlXpOsIFryMXVUMKp4ghol++7BleBilZkc1mfXs1VjAhzwnDn3qQ+MX7z/AKxPX2u1pyDPOUep5KRwFjgKrIWO9Inu"
    "6rxzeXg4U+YXXz355Z80Vu3Zn964+8ebz//w/tN3//shl41klLz/+LXvPn71e89f+cgfsnn67qMXvmKzez9+7U0PbLPnbD6S"
    "Mk76ls17N2/ZhFa5rvLp6dP74+u6yl9/8au7P75z6335i1xGvHuTxXPteTkfRVCmXY/6/y8x6MXxb7/5/U06NWQmmwwke85A"
    "ZUDbszrs5JSR1BEgepEanks429V5IatGktVKnXe7vzzvnc1xKc+Ww3GpNkGrAeS6y9pnytZPDdUJ9Al5xfN8ul7uy7I+De44"
    "rP3b4ONIAsP+lny3WCWWnHE7GBfsmFbqyBFVAjqePEeVgBxAt4qnxEGfDZutUHqqXmTZ8WaKGc5lR4OrLdL4YcD2jLpXVd/0"
    "WYZ/Bw3xXMLaeBazXVo5ZOPg8wp4Bt6j+nPZWQY572cONs6LaOV063jevlk2gc+lLMJhkgwQnoNou+mgz7fnHcW9v+Uy0/15"
    "e8Rwbr7TOIPo2RbNcRJt1x6zzk3b7PzSNcJpsojmk+ZO43TCs4rMJJcNlx/iY6bvpkX6JbqmT64ofTLxy7MedN3x8ZPrrOvL"
    "3Po+SPe5vS+i+aS5L5KZSTrCO4dkD6W0K2f107ffe/qjf7/vn+k7RUfdQ1o3TF1RWlss9v0gwu4vfbzSZLT7m2B7aa3Vo+f6"
    "JBqXIsK7ulxdWKTLbj8tTNipbin47druE/23on2x+tXUhg8ZZ9ijJMkeWdD+nnoULTq3mJtV66jsPst+K3WrfMxqPijvn60e"
    "kX9L8Uyes1N3ruvGedFcHM8MWh0WBZ3sUq6aH+beOPpdCxciOi/7bcOVD2iycNWkqWXp2HVjtgxM+pbzJYIvbsn1SknrSjnv"
    "Ms33mEQr4mMmPNV97/VJkt3kHYR/mRvO1J6pPRL9M/E9UXuldh0nmgzrlZh/1/XCYe0fiG5b3g4a5zDdke96BKDD3B6m8Tpj"
    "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"
    "as9XaEVxWJzDnMfFf/mX/wPAMMp/"
)
VERIFIED_MAP = json.loads(decompress(b64decode(VERIFIED_MAP_DATA)))
# Show only the common name of each mountain: drop other names in （） and the summit name in ＜＞.
for _feature in (peak for _area in VERIFIED_MAP.values() for peak in _area.get("peaks", [])):
    _feature["name"] = re.split("[（＜(<]", _feature["name"])[0].strip()
    if _feature.get("reading"):
        _feature["reading"] = re.split("[（＜(<]", _feature["reading"])[0].strip()

# 県章の由来に出てくる山・川・湖は、地形タブで紹介し、地形の問題の候補にも入れる。
EMBLEM_EXTRA_PEAKS = {
    # 国土地理院「日本の主な山岳標高」の山名・標高。位置は最高地点付近。
    "10": [("榛名山", "はるなさん", 1449, "36.4772,138.8508"), ("妙義山", "みょうぎさん", 1104, "36.296,138.746")],
}
for _pid, _peaks in EMBLEM_EXTRA_PEAKS.items():
    for _name, _reading, _height, _location in _peaks:
        VERIFIED_MAP[_pid]["peaks"].append(dict(name=_name, reading=_reading, height=_height,
                                                point=project(_pid, _location)))
# 桜島の最高峰（北岳）は「御岳」として収録されているので、山の名前で示す。
for _feature in VERIFIED_MAP["46"]["peaks"]:
    if _feature["name"] == "御岳" and _feature["height"] == 1117:
        _feature.update(name="桜島", reading="さくらじま")
EMBLEM_LANDFORMS = {
    "06": {"最上川": "山形県の県章は、この最上川の流れも表しています。"},
    "10": {name: "群馬県の県章には、赤城山・榛名山・妙義山の3つの山がえがかれています。"
           for name in ("赤城山", "榛名山", "妙義山")},
    "16": {"立山": "富山県の県章は、この立山の形がもとになっています。"},
    "19": {"富士山": "山梨県の県章のまわりは、富士山の形です。"},
    "22": {"富士山": "静岡県の県章は、富士山と静岡県の形を表しています。"},
    "25": {"琵琶湖": "滋賀県の県章のまん中の丸いところは、琵琶湖です。"},
    "38": {"石鎚山": "愛媛県の県章の緑は、石鎚山などの自然を表しています。"},
    "46": {"桜島": "鹿児島県の県章のまん中の丸は、桜島です。"},
}

# Shared land boundaries in the app's prefecture geometry.
LAND_NEIGHBORS = {
    row[:2]: row.split()[1:] for row in """
02 03 05
03 02 04 05
04 03 05 06 07
05 02 03 04 06
06 04 05 07 15
07 04 06 08 09 10 15
08 07 09 11 12
09 07 08 10
10 07 09 11 15 20
11 08 10 12 13 19 20
12 08 11 13
13 11 12 14 19
14 13 19 22
15 06 07 10 16 20
16 15 17 20 21
17 16 18 21
18 17 21 25 26
19 11 13 14 20 22
20 10 11 15 16 19 21 22 23
21 16 17 18 20 23 24 25
22 14 19 20 23
23 20 21 22 24
24 21 23 25 26 29 30
25 18 21 24 26
26 18 24 25 27 28 29
27 26 28 29 30
28 26 27 31 33
29 24 26 27 30
30 24 27 29
31 28 32 33 34
32 31 34 35
33 28 31 34
34 31 32 33 35
35 32 34
36 37 38 39
37 36 38
38 36 37 39
39 36 38
40 41 43 44
41 40 42
42 41
43 40 44 45 46
44 40 43 45
45 43 44 46
46 43 45
""".strip().splitlines()
}
# Nearby coasts across straits and bays. Okinawa uses an inset in MAP.
SEA_NEIGHBORS = {}
for first, second in (
    ("01", "02"), ("12", "14"), ("28", "36"), ("33", "37"),
    ("34", "38"), ("35", "40"), ("41", "43"), ("42", "43"),
):
    SEA_NEIGHBORS.setdefault(first, []).append(second)
    SEA_NEIGHBORS.setdefault(second, []).append(first)


# One documented example tied to the industry taught for each prefecture.
# Examples may be regional products, named varieties, individual products or local dishes.
CORE_RIVERS = set("""
石狩川 天塩川 岩木川 北上川 雄物川 米代川 最上川 阿武隈川 那珂川 鬼怒川
利根川 荒川 多摩川 相模川 信濃川 阿賀野川 庄川 黒部川 手取川 九頭竜川
富士川 木曽川 大井川 天竜川 矢作川 宮川 淀川 大和川 熊野川 紀の川
千代川 斐伊川 旭川 吉井川 太田川 江の川 吉野川 肱川 渡川 筑後川
球磨川 大野川 大淀川 川内川
""".split())
CORE_PEAKS = set("""
大雪山 利尻山 岩木山 岩手山 栗駒山 蔵王山 月山 鳥海山 磐梯山 燧ヶ岳
筑波山 男体山 三本槍岳 赤城山 高尾山 丹沢山 箱根山 妙高山 立山 白山
富士山 赤岳 槍ヶ岳 乗鞍岳 間ノ岳 茶臼山 御在所山 伊吹山 比叡山
六甲山 大台ヶ原山 大山 三瓶山 剣山 石鎚山 英彦山 雲仙岳 阿蘇山
くじゅう連山 霧島山 祖母山 榛名山 妙義山 桜島
""".split())

# Sea names use coastal reference points in latitude and longitude.
# Inland prefectures have no sea labels. Keep enclosed seas distinct from ocean-facing shores.
SEA_AREAS = {
    "太平洋": """
01:41.8,144.5 02:40.8,142.3 03:39.5,142.3 04:38.82,142.15 07:37.5,141.65
08:36.35,141.2 12:35.55,141.15 13:34.45,140.4 14:34.95,139.45
22:34.6,138.95 23:34.39,137.2 24:34.02,137.2 30:33.5,135.6 36:33.65,134.95
39:33.13,133.65 45:32.0,132.02 46:30.62,131.15 47:25.5,128.7
""",
    "日本海": """
01:43.5,138.5 02:40.9,139.7 05:39.75,139.1 06:38.75,139.2 15:38.2,138.18
16:37.1,137.38 17:37.45,136.1 18:36.05,135.65 26:35.92,135.18 28:35.88,134.72
31:35.82,134.08 32:35.8,132.9 35:34.73,131.15 40:34.0,130.2
""",
    "瀬戸内海": """
27:34.62,135.14 28:34.52,134.52 33:34.43,134.1 34:34.13,132.85 35:33.73,132.02
36:34.3,134.68 37:34.54,133.78 38:34.12,132.89 40:33.86,131.24 44:33.61,131.89
""",
    "オホーツク海": "01:45.05,144.3",
    "東シナ海": "42:32.65,128.78 43:32.23,129.88 46:31.55,129.65 47:27.3,126.2",
    "有明海": "40:33.03,130.37 41:33.04,130.23 42:32.84,130.35 43:32.69,130.33",
    "東京湾": "12:35.51,139.83 13:35.57,139.88 14:35.37,139.83",
    "伊勢湾": "23:34.78,136.8 24:34.69,136.8",
}
SEA_LABELS = {}
for sea, sites in SEA_AREAS.items():
    for site in sites.split():
        pid, lat_lon = site.split(":")
        SEA_LABELS.setdefault(pid, []).append(dict(name=sea, point=project(pid, lat_lon)))

# Original, source-hosted photographs: the default row is the regional specialty.
LAND_ROWS = """
01|area|43.12,144.51 43.20,144.31 43.51,144.26 43.78,144.65 43.68,145.01 43.53,145.10 43.37,145.34 43.16,145.47 43.06,144.93
02|area|40.53,140.42 40.58,140.31 40.86,140.30 41.03,140.29 41.06,140.50 40.82,140.55 40.63,140.64
04|area|37.97,140.89 38.10,140.79 38.27,140.88 38.37,141.00 38.36,141.13 38.20,141.11 37.97,140.96
05|area|39.04,140.47 39.13,140.38 39.30,140.38 39.52,140.39 39.59,140.47 39.50,140.60 39.24,140.64 39.07,140.56
06|area|38.18,140.30 38.32,140.21 38.53,140.24 38.62,140.34 38.44,140.43 38.25,140.40
07|area|37.72,140.43 37.77,140.32 37.86,140.44 37.88,140.58 37.77,140.58
08|water|36.10,140.28 36.08,140.35 36.12,140.39 36.08,140.44 36.04,140.43 35.99,140.51 35.96,140.63 35.93,140.56 35.97,140.47 35.99,140.40 36.03,140.36 36.06,140.34 36.07,140.27
09|area|37.17,139.97 37.12,139.88 37.03,139.91 36.94,140.03 37.00,140.12 37.11,140.06
10|area|36.46,138.44 36.49,138.30 36.59,138.35 36.62,138.54 36.55,138.64 36.48,138.55
11|river|36.18,138.96 36.22,139.08 36.25,139.13 36.28,139.20 36.27,139.28 36.23,139.37 36.20,139.45 36.15,139.56 36.16,139.67 36.13,139.76 36.10,139.84
12|coast|35.69,140.71 35.64,140.64 35.58,140.56 35.51,140.48 35.44,140.43 35.36,140.39
13|area|35.77,139.33 35.78,139.36 35.78,139.41 35.77,139.46 35.75,139.43 35.75,139.37
14|water|35.27,139.11 35.29,139.30 35.30,139.52 35.23,139.66 35.01,139.52 34.96,139.23 35.10,139.10
15|area|37.44,138.78 37.61,138.72 37.79,138.87 37.98,139.03 38.17,139.39 38.00,139.48 37.80,139.27 37.61,139.07 37.45,138.92
16|area|36.52,136.87 36.57,136.80 36.73,136.86 36.75,136.99 36.64,137.09 36.54,137.05
17|water|36.65,136.63 36.69,136.64 36.71,136.69 36.68,136.71 36.65,136.70 36.63,136.67
18|coast|36.05,136.00 35.98,135.96 35.92,135.95 35.88,135.96 35.82,136.00 35.78,136.05 35.72,136.02
19|area|35.54,138.49 35.63,138.44 35.71,138.54 35.71,138.74 35.65,138.79 35.55,138.65
20|river|35.97,138.60 36.01,138.54 36.04,138.50 36.12,138.47 36.22,138.48 36.32,138.44 36.39,138.32 36.47,138.19 36.55,138.14 36.59,138.20 36.66,138.24 36.72,138.30 36.80,138.38 36.85,138.37 36.92,138.43 36.98,138.54 37.01,138.59
21|river|36.03,136.91 35.95,136.90 35.86,136.88 35.75,136.93 35.67,136.93 35.60,136.91 35.55,136.80 35.48,136.78 35.44,136.78 35.41,136.73 35.35,136.72 35.27,136.66 35.17,136.67 35.10,136.67
22|area|34.69,138.03 34.78,138.01 34.89,138.09 34.93,138.18 34.85,138.21 34.75,138.15 34.68,138.08
23|area|34.57,137.01 34.59,137.02 34.65,137.09 34.70,137.24 34.73,137.39 34.66,137.40 34.61,137.25 34.56,137.13
24|water|34.30,136.73 34.34,136.79 34.33,136.84 34.31,136.87 34.26,136.82 34.25,136.78
25|water|35.15,135.92 35.24,135.94 35.32,136.04 35.43,136.06 35.50,136.16 35.42,136.26 35.33,136.26 35.24,136.19 35.16,136.07 35.07,135.95 35.01,135.89 35.05,135.87
26|river|34.95,135.94 34.90,135.90 34.89,135.87 34.89,135.82 34.92,135.80 34.92,135.76 34.91,135.70
27|area|34.42,135.28 34.56,135.38 34.72,135.42 34.85,135.49 34.86,135.65 34.74,135.68 34.61,135.68 34.48,135.56 34.37,135.37
28|area|34.16,134.60 34.34,134.64 34.64,134.93 34.66,135.06 34.51,135.03 34.25,134.95 34.16,134.82
29|river|34.34,136.01 34.32,135.94 34.33,135.90 34.33,135.82 34.40,135.77 34.39,135.73 34.35,135.69 34.34,135.63 34.32,135.58
30|river|34.23,135.59 34.18,135.52 34.14,135.48 34.10,135.43 34.08,135.39 34.06,135.34 34.07,135.27 34.08,135.23 34.09,135.17 34.09,135.10
31|area|35.54,134.20 35.55,134.22 35.55,134.26 35.54,134.27 35.53,134.25 35.53,134.22
32|water|35.42,132.83 35.46,132.83 35.48,132.94 35.47,133.03 35.45,133.05 35.41,133.00 35.40,132.90
33|area|34.49,133.72 34.60,133.68 34.72,133.83 34.73,133.96 34.67,134.11 34.54,134.11 34.46,133.91
34|water|34.10,132.20 34.27,132.24 34.38,132.37 34.37,132.48 34.27,132.58 34.13,132.52 33.99,132.37
35|water|33.94,130.86 33.97,130.92 33.96,130.96 33.99,131.00 33.96,131.02 33.93,130.97 33.92,130.91
36|river|34.04,133.83 34.03,133.93 34.05,134.01 34.05,134.11 34.06,134.19 34.08,134.26 34.06,134.34 34.09,134.40 34.11,134.45 34.10,134.54 34.09,134.61
37|area|34.10,133.64 34.12,133.61 34.18,133.66 34.24,133.71 34.23,133.75 34.14,133.75 / 34.19,133.79 34.22,133.78 34.30,133.76 34.31,133.83 34.34,133.90 34.30,133.96 34.24,133.98 34.18,133.91 34.15,133.87 / 34.23,134.00 34.31,133.98 34.37,134.05 34.36,134.13 34.31,134.20 34.25,134.19 34.20,134.10
38|water|33.01,132.22 33.15,132.23 33.33,132.27 33.49,132.39 33.48,132.47 33.33,132.52 33.16,132.51 32.98,132.47
39|area|33.46,133.40 33.56,133.41 33.59,133.53 33.58,133.68 33.53,133.76 33.47,133.68 33.47,133.53
40|area|33.03,130.37 33.18,130.36 33.31,130.45 33.41,130.59 33.36,130.72 33.23,130.68 33.13,130.59 33.01,130.50
41|water|33.24,130.18 33.17,130.32 33.03,130.43 32.87,130.48 32.72,130.38 32.73,130.24 32.90,130.14 33.09,130.10
42|water|33.10,129.56 33.23,129.52 33.28,129.58 33.24,129.68 33.14,129.70 33.07,129.66
44|area|33.40,131.48 33.54,131.36 33.67,131.46 33.69,131.64 33.57,131.74 33.43,131.69
45|area|31.84,131.37 31.92,131.31 32.03,131.32 32.15,131.40 32.24,131.49 32.19,131.56 32.04,131.55 31.87,131.48
46|area|31.16,130.28 31.28,130.20 31.50,130.21 31.63,130.30 31.62,130.57 31.44,130.62 31.22,130.66 31.13,130.57
47|area|26.03,127.61 26.08,127.95 26.30,127.94 26.40,128.06 26.65,128.26 26.86,128.35 26.89,128.18 26.72,128.00 26.55,127.84 26.43,127.68 26.21,127.60
"""

def land_overlay(pid, kind, rings):
    path = []
    for ring in rings.split("/"):
        coordinates = [",".join(map(str, project(pid, point))) for point in ring.split()]
        path.append("M"+"L".join(coordinates)+("Z" if kind in ("area", "water") else ""))
    return {"kind":kind, "path":"".join(path)}


LAND_OVERLAYS = {}
for row in LAND_ROWS.strip().splitlines():
    pid, kind, rings = row.split("|")
    LAND_OVERLAYS[pid] = land_overlay(pid, kind, rings)

# The same main channel is called Chikuma in Nagano and Shinano in Niigata.
chikuma = next((river for river in VERIFIED_MAP["20"]["rivers"] if river["name"] == "信濃川"), None)
if chikuma:
    LAND_OVERLAYS["20"] = {"kind":"river", "path":chikuma["path"], "alias":chikuma["name"]}


# Other industries and specialties to discover after the main lesson.
# Question identities needed to validate already recorded version-3 rounds.
ARCHIVE_QUESTIONS_V3 = {
    '01': ('geography.discovery.01.land', 'geography.discovery.01.product'),
    '02': ('geography.discovery.02.land', 'geography.discovery.02.product'),
    '03': ('geography.discovery.03.land', 'geography.discovery.03.product'),
    '04': ('geography.discovery.04.land', 'geography.discovery.04.product'),
    '05': ('geography.discovery.05.land', 'geography.discovery.05.product'),
    '06': ('geography.discovery.06.land', 'geography.discovery.06.product'),
    '07': ('geography.discovery.07.land', 'geography.discovery.07.product'),
    '08': ('geography.discovery.08.land', 'geography.discovery.08.product'),
    '09': ('geography.discovery.09.land', 'geography.discovery.09.product'),
    '10': ('geography.discovery.10.land', 'geography.discovery.10.product'),
    '11': ('geography.discovery.11.land', 'geography.discovery.11.product'),
    '12': ('geography.discovery.12.land', 'geography.discovery.12.product'),
    '13': ('geography.discovery.13.land', 'geography.discovery.13.product'),
    '14': ('geography.discovery.14.land', 'geography.discovery.14.product'),
    '15': ('geography.discovery.15.land', 'geography.discovery.15.product'),
    '16': ('geography.discovery.16.land', 'geography.discovery.16.product'),
    '17': ('geography.discovery.17.land', 'geography.discovery.17.product'),
    '18': ('geography.discovery.18.land', 'geography.discovery.18.product'),
    '19': ('geography.discovery.19.land', 'geography.discovery.19.product'),
    '20': ('geography.discovery.20.land', 'geography.discovery.20.product'),
    '21': ('geography.discovery.21.land', 'geography.discovery.21.product'),
    '22': ('geography.discovery.22.land', 'geography.discovery.22.product'),
    '23': ('geography.discovery.23.land', 'geography.discovery.23.product'),
    '24': ('geography.discovery.24.land', 'geography.discovery.24.product'),
    '25': ('geography.discovery.25.land', 'geography.discovery.25.product'),
    '26': ('geography.discovery.26.land', 'geography.discovery.26.product'),
    '27': ('geography.discovery.27.land', 'geography.discovery.27.product'),
    '28': ('geography.discovery.28.land', 'geography.discovery.28.product'),
    '29': ('geography.discovery.29.land', 'geography.discovery.29.product'),
    '30': ('geography.discovery.30.land', 'geography.discovery.30.product'),
    '31': ('geography.discovery.31.land', 'geography.discovery.31.product'),
    '32': ('geography.discovery.32.land', 'geography.discovery.32.product'),
    '33': ('geography.discovery.33.land', 'geography.discovery.33.product'),
    '34': ('geography.discovery.34.land', 'geography.discovery.34.product'),
    '35': ('geography.discovery.35.land', 'geography.discovery.35.product'),
    '36': ('geography.discovery.36.land', 'geography.discovery.36.product'),
    '37': ('geography.discovery.37.land', 'geography.discovery.37.product'),
    '38': ('geography.discovery.38.land', 'geography.discovery.38.product'),
    '39': ('geography.discovery.39.land', 'geography.discovery.39.product'),
    '40': ('geography.discovery.40.land', 'geography.discovery.40.product'),
    '41': ('geography.discovery.41.land', 'geography.discovery.41.product'),
    '42': ('geography.discovery.42.land', 'geography.discovery.42.product'),
    '43': ('geography.discovery.43.land', 'geography.discovery.43.product'),
    '44': ('geography.discovery.44.land', 'geography.discovery.44.product'),
    '45': ('geography.discovery.45.land', 'geography.discovery.45.product'),
    '46': ('geography.discovery.46.land', 'geography.discovery.46.product'),
    '47': ('geography.discovery.47.land', 'geography.discovery.47.product'),
}
ARCHIVE_QUESTION_SKILLS = ("map", "industry")

# Each row begins with a map landmark and explains the link between place and activity.
# The first two cards for each prefecture have a question and two comparable alternatives.
EXAM_INDUSTRY_ROWS = """
01|畑作|十勝平野の畑作|とかちへいやのはたさく|帯広市周辺|42.92,143.20|広く平らな畑で、大型機械を使って小麦・じゃがいも・てんさい・豆を栽培する。畑ごとに作る物を年ごとに替える輪作は、同じ作物を作り続けたときの病害などを抑える工夫。
01|畜産|根釧台地の酪農|こんせんだいちのらくのう|別海町周辺|43.39,145.12|夏も涼しく、海からの霧が入る根釧台地では、広い草地で牧草を育てて乳牛を飼う。生乳は飲用のほか、バターやチーズの原料にもなる。
01|稲作|石狩平野の米|いしかりへいやのこめ|岩見沢市周辺|43.20,141.77|石狩川流域では湿地の排水や品種改良が進み、稲作が広がった。北海道の中でも、十勝の畑作や根釧の酪農とは土地の使い方が異なる。
01|漁業|ホタテガイ|ほたてがい|オホーツク海沿岸・紋別市|44.36,143.36|オホーツク海沿岸では、稚貝を海底にまいて大きく育った貝を漁獲する方式がある。青森の陸奥湾で貝をつるして育てる方式と比べられる。
02|果樹|りんご|りんご|弘前市周辺|40.60,140.46|岩木山のふもとなど、津軽地方にりんご園が広がる。涼しい気候を生かし、収穫後は低温で貯蔵して出荷時期を調整する。
02|水産養殖|ホタテガイ養殖|ほたてがいようしょく|陸奥湾・平内町沖|40.96,140.89|陸奥湾は外海より波が穏やかで、稚貝をかごやロープにつるして育てやすい。湾の内側で営む養殖と、外海で行う漁業を地図で比べよう。
03|水産養殖|わかめ養殖|わかめようしょく|三陸海岸・大船渡湾|39.02,141.74|三陸のリアス海岸は入り江が多い。外海より波が穏やかな湾で、海面近くに張ったロープにわかめを育てる。
03|伝統工芸|南部鉄器|なんぶてっき|盛岡市周辺|39.70,141.15|盛岡や奥州で受け継がれてきた鋳物。溶かした鉄を型に流し込み、鉄瓶やなべなどを作る。
04|稲作|大崎平野の米|おおさきへいやのこめ|大崎市・古川周辺|38.57,140.96|大崎平野に水田が広がる。川の水を用水路で田に引き、低地では排水も工夫して米を育てる。
04|水産養殖|カキ養殖|かきようしょく|松島湾周辺|38.36,141.08|松島湾や石巻周辺では、カキの稚貝を付けた資材を海につるして育てる。入り江の多い地形が養殖場の立地に関わる。
05|稲作|秋田平野の米|あきたへいやのこめ|秋田市南部・雄物川下流|39.65,140.15|雄物川下流などの平野では水田が広がる。冬に積もった雪が解けて川に流れ、用水路を通して田に水を引く。
05|林業|秋田杉|あきたすぎ|能代市・米代川下流|40.21,140.04|米代川流域の森林資源と木材を運び出しやすい位置を背景に、能代では木材の加工が発達した。杉は建築材などに使われる。
06|果樹|さくらんぼ|さくらんぼ|東根市周辺|38.43,140.39|山形盆地の東根や天童では果樹栽培が盛ん。さくらんぼは実が熟す時期の雨で割れることがあり、雨よけの屋根を使う園地がある。
06|稲作|庄内平野の米|しょうないへいやのこめ|酒田市・庄内平野|38.89,139.88|最上川の下流には広い平野がある。用水・排水を整えた水田で稲作が行われ、酒田は米を運び出す港としても発展した。
07|果樹|桃|もも|福島市・福島盆地|37.78,140.45|阿武隈川流域の福島盆地では桃などの果樹が作られる。収穫した桃は傷みやすいため、選果・箱詰めをして早く出荷する。
07|稲作|会津盆地の米|あいづぼんちのこめ|会津坂下町周辺|37.56,139.82|会津盆地では川から水を引いて稲作を行う。県内でも福島盆地の果樹と会津盆地の稲作のように、作物の分布に違いがある。
08|農産物|メロン|めろん|鉾田市周辺|36.16,140.52|鹿島灘に近い鉾田では、ハウスなどを使って温度や水分を調整しながらメロンを育てる。首都圏の市場へも出荷する。
08|工業地域|鹿島臨海工業地域|かしまりんかいこうぎょうちいき|鹿島港・神栖市|35.93,140.70|陸地を掘り込んで整備した鹿島港は、大型船で原料を運びやすい。周辺に鉄鋼や石油化学の工場が集まった。
08|食品加工|水戸の納豆|みとのなっとう|水戸市周辺|36.37,140.47|大豆を納豆菌で発酵させる加工食品。水戸の名産として知られる。作物としての大豆の産地と、加工食品の名産地は分けて考えよう。
09|農産物|いちご|いちご|真岡市周辺|36.44,140.01|真岡市などでは冬も日照を利用し、ハウスで温度を調整していちごを育てる。屋外では寒い時期にも出荷できる。
09|機械工業|自動車工業|じどうしゃこうぎょう|上三川町周辺|36.47,139.91|県南部には自動車の組立工場や関連工場がある。内陸でも道路を通じて部品を集め、製品を出荷できる。
10|高原野菜|キャベツ|きゃべつ|嬬恋村周辺|36.53,138.51|嬬恋村は標高が高く、夏でも比較的涼しい。平地が暑い時期にキャベツを生産し、東京などの市場に送る。
10|機械工業|自動車工業|じどうしゃこうぎょう|太田市周辺|36.29,139.38|太田市周辺には自動車の組立工場と部品工場が集まる。高速道路などを利用して部品や完成車を運ぶ北関東の内陸工業の例。
11|近郊農業|ねぎ|ねぎ|深谷市周辺|36.20,139.28|深谷周辺では利根川と荒川の間の農地で野菜が生産される。大きな消費地に近く、ねぎなどを首都圏の市場へ出荷できる。
11|機械工業|内陸の自動車工業|ないりくのじどうしゃこうぎょう|寄居町周辺|36.12,139.22|寄居町などに自動車工場がある。県内を通る高速道路は、内陸の工場と部品の供給先や出荷先をつなぐ。
11|茶|狭山茶|さやまちゃ|入間市周辺|35.82,139.36|県西部の入間市や所沢市周辺には茶畑がある。茶の栽培に比較的冷涼な地域で、冬の寒さに備えて栽培を工夫してきた。
12|畑作|落花生（ピーナッツ）|らっかせい、ぴーなっつ|八街市周辺|35.67,140.32|八街市など、下総台地の水はけのよい畑で育てる。花が咲いたあと、実が育つ部分が土に入り、地中でさやができる。
12|工業地域|京葉工業地域|けいようこうぎょうちいき|東京湾岸・市原市|35.54,140.06|千葉県側の東京湾岸に石油精製や化学工業の工場が集まる。大型船で原油を運び、配管で工場同士をつないで原料を受け渡す。
12|漁業|銚子の漁業|ちょうしのぎょぎょう|銚子漁港|35.75,140.86|利根川の河口付近に銚子漁港があり、太平洋でとれたいわしやさばなどが水揚げされる。水揚げ後に冷凍や加工を行う施設もある。
13|工業|印刷・出版|いんさつしゅっぱん|千代田区・文京区周辺|35.71,139.75|出版社や新聞社などが集まり、編集と印刷を近い場所で行いやすかった。大都市では、人や情報の集まりが産業の立地に関わる。
13|近郊農業|小松菜|こまつな|江戸川区周辺|35.71,139.89|江戸川区は小松菜ゆかりの地。都市の中でも畑が残る場所では、鮮度が大事な葉物野菜を近い消費地へ届けられる。
13|サービス業|金融・商業|きんゆうしょうぎょう|丸の内・大手町|35.68,139.77|交通が便利で人や情報が集まる都心には、銀行や企業の本社などが集中する。ものを作る工業とは異なる第三次産業の例。
14|工業地帯|京浜工業地帯|けいひんこうぎょうちたい|川崎市・横浜市の湾岸|35.50,139.74|川崎や横浜の臨海部には鉄鋼や石油化学などの工場が立地する。東京側にもつながる工業地帯で、港から原料を受け入れやすい。
14|近郊農業|だいこん|だいこん|三浦市周辺|35.17,139.63|三浦半島では海の影響で冬も比較的温暖で、冬から春にかけてだいこんを出荷する。東京や横浜が近いことも出荷に便利。
15|稲作|越後平野の米|えちごへいやのこめ|新潟市南部・越後平野|37.80,139.02|信濃川や阿賀野川下流の広い低地に水田が広がる。水を引くだけでなく、低地にたまる水を排水する工夫も稲作を支えてきた。
15|地場工業|燕三条の金属加工|つばめさんじょうのきんぞくかこう|燕市・三条市|37.65,138.93|燕では金属製の食器、三条では刃物や工具などの生産が発達した。小さな工場が工程を分担する地場産業の一例。
16|稲作|砺波平野の米|となみへいやのこめ|砺波市周辺|36.64,136.97|庄川などがつくった扇状地で、水路を整えて水田を開いた。田の中に屋敷林に囲まれた家が点在する散居村の景観が見られる。
16|工業|医薬品工業|いやくひんこうぎょう|富山市周辺|36.70,137.22|家庭に薬を預け、使った分の代金を後で受け取る売薬が富山で発達した。現在の医薬品製造につながる歴史的な背景の一つ。
17|伝統工芸|金沢箔|かなざわはく|金沢市周辺|36.57,136.66|金などの金属を何度も打ち延ばして、ごく薄い箔にする。金箔は仏具や工芸品、建物の装飾などにも利用される。
17|稲作|加賀平野の米|かがへいやのこめ|白山市・手取川下流|36.48,136.56|手取川の扇状地とその周辺では、用水路で水を分けて田をうるおしてきた。川と平野の関係から稲作の広がりを考えられる。
18|地場工業|めがね枠|めがねわく|鯖江市周辺|35.96,136.18|鯖江や福井では、めがね枠の生産が地場産業として発展した。加工、組立、仕上げを行う事業所が地域内に集まる。
18|漁業|越前がに|えちぜんがに|越前町沿岸|35.93,135.99|福井県の港で水揚げされる雄のズワイガニの呼び名。日本海の海底近くにすむカニをとる漁業で、養殖とは異なる。
19|果樹|ぶどう|ぶどう|甲州市・勝沼周辺|35.66,138.73|甲府盆地のふちでは、水はけのよい扇状地などが果樹園に使われる。ぶどうは生食用と、ワインなどの加工用がある。
19|果樹|桃|もも|笛吹市周辺|35.64,138.65|笛吹市周辺では桃畑が広がる。甲府盆地の果樹はぶどうだけでなく、桃も重要で、春の花や夏の収穫時期に景観が変わる。
20|高原野菜|レタス|れたす|川上村周辺|35.98,138.58|川上村などの標高が高い地域では夏でも比較的涼しい。収穫後に冷やし、鮮度を保ったまま大都市へ出荷する。
20|機械工業|精密機械工業|せいみつきかいこうぎょう|諏訪湖周辺|36.05,138.07|諏訪地域では時計などの精密なものづくりが発展し、細かな加工を得意とする工場が集まった。海岸でなくても発達した内陸工業の例。
21|窯業|美濃焼|みのやき|多治見市・土岐市周辺|35.34,137.15|岐阜県南東部の東濃では、陶磁器用の土を利用し、茶わんや皿などの生産が発達した。愛知県の瀬戸焼とは産地を区別する。
21|林業・木工|飛騨の木工|ひだのもっこう|高山市周辺|36.15,137.25|山地が多い飛騨では木材と木を加工する技術を生かし、家具などが作られる。東濃の陶磁器とは、産地も材料も異なる。
22|茶|茶|ちゃ|牧之原台地周辺|34.80,138.19|牧之原台地には茶畑が広がる。水はけのよい台地などで茶を栽培し、摘んだ葉を蒸すなどして加工する。
22|機械工業|楽器・オートバイ|がっき、おーとばい|浜松市周辺|34.75,137.73|浜松では楽器づくりと二輪車工業が発展してきた。静岡県の工業を学ぶときは、牧之原の茶畑と浜松の工業を地図で区別する。
23|機械工業|中京の自動車工業|ちゅうきょうのじどうしゃこうぎょう|豊田市周辺|35.05,137.16|豊田市周辺では部品工場と組立工場が分担して車を作る。完成車は道路を通じて港にも運ばれ、国内外へ出荷される。
23|窯業|瀬戸焼|せとやき|瀬戸市周辺|35.23,137.10|瀬戸では陶磁器に適する土を利用して焼き物の技術が育った。茶わんや皿などの生産を県境近くの美濃焼と比べられる。
24|水産養殖|真珠養殖|しんじゅようしょく|志摩市・英虞湾|34.30,136.81|英虞湾の入り江には波が穏やかな場所がある。そこでアコヤガイを育て、貝の中で真珠をつくらせる。
24|工業|石油化学コンビナート|せきゆかがくこんびなーと|四日市市の伊勢湾岸|34.95,136.64|四日市の港の近くには、石油を精製し、原料を受け取って化学製品を作る工場が集まる。パイプで工場同士をつなぐ。
25|稲作|近江米|おうみまい|彦根市周辺・湖東平野|35.25,136.22|琵琶湖の東側の平野などには水田が広がる。川や湖の水を農業に利用しながら、田から流れる水が湖の水質に与える影響にも配慮する。
25|内水面漁業|琵琶湖の漁業|びわこのぎょぎょう|近江八幡市沖・琵琶湖|35.17,136.01|海のない滋賀県では、琵琶湖でアユの仲間やビワマスなどの漁業が行われる。湖でとれる魚を使った保存食にふなずしがある。
26|茶|宇治茶|うじちゃ|宇治市周辺|34.89,135.81|宇治や京都府南部では茶の栽培・加工が盛ん。玉露や抹茶の原料のてん茶には、収穫前に覆いをかける栽培方法がある。
26|伝統工芸|西陣織|にしじんおり|京都市上京区周辺|35.03,135.74|京都市の西陣では、先に染めた糸を組み合わせて複雑な模様を織る。帯などに使われ、染め・織りなどを分業して作る。
27|工業地帯|阪神工業地帯|はんしんこうぎょうちたい|堺市・大阪湾岸|34.60,135.43|大阪と神戸を中心に広がり、堺の臨海部などに鉄鋼の工場がある。港と都市の市場を利用した工業が集まる。
27|地場工業|町工場の部品づくり|まちこうばのぶひんづくり|東大阪市周辺|34.67,135.59|東大阪には、金属を削る、曲げる、ねじを作るなど、それぞれの加工が得意な工場が集まる。近い工場同士で工程を分担しやすい。
28|機械工業|造船業|ぞうせんぎょう|神戸港周辺|34.66,135.19|神戸港周辺では船を造る工業が発達した。大きな船を直接海へ出せる岸壁が必要で、港の近くに立地する。
28|農産物|たまねぎ|たまねぎ|南あわじ市周辺|34.30,134.79|淡路島南部では、田で米を作ったあとにたまねぎを育てる例がある。温暖な気候を生かし、収穫後は乾燥させて出荷する。
29|林業|吉野の林業|よしののりんぎょう|吉野町・川上村周辺|34.36,135.93|吉野川の上流では杉やヒノキを植え、枝打ちや間伐をしながら長い年月をかけて育ててきた。建築材として使われる。
29|果樹|柿|かき|五條市周辺|34.35,135.69|五條市など吉野川沿いの斜面では柿を栽培する。日当たりや水はけを考えて果樹園の場所が選ばれている。
30|果樹|みかん|みかん|有田市周辺|34.08,135.13|有田川流域では温暖な気候と、日当たり・水はけのよい斜面を利用してみかんを育てる。海岸近くの段々畑も産地の目印。
30|果樹・加工|梅|うめ|みなべ町周辺|33.77,135.32|みなべ・田辺では斜面などに梅林が広がる。収穫した梅は塩漬けや天日干しなどの工程を経て梅干しになる。
31|果樹|なし|なし|倉吉市周辺|35.44,133.82|鳥取では二十世紀梨が長く栽培され、倉吉市などに果樹園がある。実に袋をかけて、傷や病害などを防ぐ工夫をする。
31|砂丘農業|らっきょう|らっきょう|鳥取市・福部砂丘|35.53,134.31|砂は水はけがよく乾きやすい。福部地区では水の管理をしながら砂丘地でらっきょうを育てて出荷する。
32|内水面漁業|ヤマトシジミ|やまとしじみ|松江市・宍道湖|35.44,133.00|宍道湖には川の淡水と中海から来る海水が混ざる。このような汽水の湖で、ヤマトシジミがとれる。
32|稲作|出雲平野の米|いずもへいやのこめ|出雲市・斐川町周辺|35.39,132.81|斐伊川下流の出雲平野では水田が広がる。同じ水辺でも、宍道湖の漁業と平野の稲作では水の使い方が違う。
33|工業地域|水島の臨海工業|みずしまのりんかいこうぎょう|倉敷市・水島|34.51,133.74|水島港の近くには製鉄、石油化学、自動車などの工場が集まる。大型船で原料や製品を運びやすい瀬戸内工業地域の一角。
33|果樹|白桃|はくとう|岡山市・一宮周辺|34.69,133.86|岡山県南部では比較的降水量が少なく、桃などの果樹栽培が行われる。白い果皮に仕上げるため袋をかけて育てる例がある。
34|機械工業|自動車工業|じどうしゃこうぎょう|広島市・府中町周辺|34.38,132.50|広島市と周辺に組立工場や部品工場が集まり、完成車は港からも出荷される。瀬戸内の海上輸送を利用する機械工業の例。
34|水産養殖|カキ養殖|かきようしょく|広島湾・江田島市周辺|34.26,132.46|広島湾では、いかだからカキをつるして育てる。島や入り江が多く、波の穏やかな水域を養殖に利用できる。
35|工業|周南の石油化学|しゅうなんのせきゆかがく|周南市・徳山湾岸|34.05,131.81|周南の湾岸では石油化学工場の集積がみられる。船で原料を受け入れ、工場が原料や製品を受け渡す瀬戸内工業地域の例。
35|水産流通|ふぐ|ふぐ|下関市・南風泊|33.95,130.91|下関には各地でとれたふぐや養殖されたふぐも集まる市場がある。水揚げ・集荷の場所と、魚をとった場所は同じとは限らない。
36|果樹|すだち|すだち|神山町周辺|33.97,134.35|神山町など、徳島の山あいで栽培されるかんきつ。完熟前の緑色の実も出荷され、香りや酸味を料理に添える。
36|水産養殖|鳴門わかめ|なるとわかめ|鳴門海峡周辺|34.22,134.60|鳴門海峡周辺ではロープを使ってわかめを育てる。海峡の潮の流れが速い海域を利用した水産養殖の例。
37|稲作|ため池を使う稲作|ためいけをつかういなさく|満濃池・まんのう町|34.15,133.89|讃岐平野は降水量が比較的少なく、大きな川が少ない。ため池に水を蓄えて水田に送り、現在は香川用水から来る水も使う。
37|食品加工|讃岐うどん|さぬきうどん|高松市周辺|34.33,134.04|小麦粉をこねて麺にする香川の食文化。小麦が作られてきた地域だが、うどんの原料には県外産や輸入小麦も使われる。
37|果樹|オリーブ|おりーぶ|小豆島町周辺|34.48,134.27|小豆島では、瀬戸内の比較的雨が少なく日照の多い環境を生かしてオリーブを栽培する。実から油をしぼることもできる。
38|果樹|みかん|みかん|八幡浜市周辺|33.46,132.42|宇和海沿いなどの傾斜地で、日当たりと水はけを生かしたかんきつ栽培を行う。険しい斜面を段々畑にした場所もある。
38|機械工業|今治の造船|いまばりのぞうせん|今治市沿岸|34.07,133.00|今治の沿岸には船を建造する造船所が立地する。瀬戸内海は島の間を船が行き来し、船を運航する事業も発達してきた。
38|水産養殖|真珠養殖|しんじゅようしょく|宇和島市・宇和海沿岸|33.24,132.49|宇和海の波が穏やかな入り江などでアコヤガイを育てて真珠をつくる。みかんを育てる斜面と、養殖を行う海が近い地域もある。
39|施設園芸|なすの促成栽培|なすのそくせいさいばい|安芸市周辺|33.50,133.91|高知は冬も比較的温暖で日照に恵まれる。ハウスで温度を調整し、露地での出荷が少ない時期にもなすを出す促成栽培を行う。
39|漁業|カツオ漁|かつおりょう|中土佐町・久礼漁港|33.33,133.23|高知は黒潮が流れる太平洋に面し、カツオの一本釣りなどが知られる。カツオのたたきのように、漁業が食文化にもつながる。
40|工業|北九州の鉄鋼業|きたきゅうしゅうのてっこうぎょう|北九州市・八幡周辺|33.88,130.81|八幡には明治期に官営製鉄所が建設された。筑豊の石炭を利用しやすいことと、港で原料を運べることが発展に関わった。
40|農産物|いちご|いちご|八女市・筑後平野|33.21,130.56|筑後地方では、ハウスの温度管理をしながらいちごを育てる。福岡は米や野菜も作るため、地域と栽培方法を結びつけて考えよう。
41|水産養殖|のり養殖|のりようしょく|佐賀市南部・有明海|33.13,130.29|有明海は潮の満ち引きの差が大きい。海に張った網にのりを育て、潮が引くと網が空気に触れる時間も利用する。
41|窯業|伊万里・有田焼|いまりありたやき|有田町・伊万里市周辺|33.18,129.89|有田では陶石を使った磁器の生産が発達した。焼き物の一部は伊万里の港から積み出され、国内外に運ばれた。
42|果樹|びわ|びわ|長崎市・茂木周辺|32.69,129.92|長崎市の茂木などでは、海沿いの比較的温暖な斜面を生かしてびわを栽培する。実は傷がつきやすく、丁寧に扱って出荷する。
42|機械工業|造船業|ぞうせんぎょう|長崎港周辺|32.74,129.85|奥深い長崎港に面して、船を造って修理できる施設が発達した。大型船を海へ出せる港が工場の立地に関わる。
43|畜産|肉牛の放牧|にくぎゅうのほうぼく|阿蘇市・阿蘇の草原|32.99,131.08|阿蘇の草原では肉用牛などを放牧する。人が草を刈り、野焼きなどで管理することも草原の維持につながっている。
43|施設園芸|トマト|とまと|八代市周辺|32.50,130.57|八代平野などでは、ハウスで温度を管理してトマトを育てる。冬から春の出荷が、夏の露地栽培が中心の産地を補う。
44|林産物|原木しいたけ|げんぼくしいたけ|豊後大野市周辺|32.98,131.58|クヌギなどの丸太にしいたけの菌を植え付け、林の中などで育てる。収穫後に乾燥させた干ししいたけは保存しやすい。
44|工業|臨海部の鉄鋼業|りんかいぶのてっこうぎょう|大分市・別府湾岸|33.26,131.68|大分市の臨海部には製鉄所が立地する。鉄鉱石などの重い原料を海外から大型船で運べる港が工場の立地を支える。
45|施設園芸|ピーマンの促成栽培|ぴーまんのそくせいさいばい|宮崎市・宮崎平野|31.98,131.44|冬も比較的暖かく日照のある宮崎平野で、ハウスを使いピーマンなどを早い時期から出荷する。高知の施設園芸と比較できる。
45|畜産|ブロイラーの飼育|ぶろいらーのしいく|都城市周辺|31.73,131.06|宮崎南西部では畜産が盛んで、肉用の鶏も飼育される。生産農場から食肉処理・加工を経て、鶏肉が各地に運ばれる。
46|畑作・加工|さつまいも|さつまいも|鹿屋市・大隅半島|31.39,130.85|火山の噴出物が積もったシラス台地は水がしみ込みやすい場所がある。大隅半島などでさつまいもを育て、でんぷんや焼酎などにも加工する。
46|畜産|養豚|ようとん|曽於市周辺|31.65,131.00|鹿児島では豚の飼育や食肉加工が盛ん。黒豚はその代表例の一つで、県内の畜産には肉用牛や肉用鶏も含まれる。
46|茶|茶|ちゃ|南九州市・知覧周辺|31.38,130.45|南薩の台地などで茶を栽培する。温暖な気候で春の新茶を早く出せ、まとまった畑では機械を使って収穫する。
47|畑作・加工|さとうきび|さとうきび|南城市周辺・沖縄本島南部|26.15,127.79|亜熱帯の温暖な気候で育つ。茎をしぼった汁から砂糖を作るため、畑と製糖工場が同じ島に立地することが多い。
47|サービス業|観光業|かんこうぎょう|恩納村沿岸|26.49,127.85|温暖な気候やサンゴ礁の海、琉球の歴史・文化を目当てに旅行者が訪れる。宿泊施設や交通、案内などのサービスにつながる。
47|果樹|パイナップル|ぱいなっぷる|東村周辺・沖縄本島北部|26.64,128.12|本島北部などの温暖な地域で育つ。生で食べるほか、加工品にもなる。さとうきびと同じ南の作物でも、使う部分や加工の仕方は異なる。
25|食品加工|ふなずし|ふなずし|高島市周辺・琵琶湖西岸|35.35,136.02|琵琶湖のフナを塩漬けにして米と発酵させる保存食。湖の漁業と周辺の稲作の両方が、食文化に結びついている。
29|果樹|なし|なし|大淀町周辺|34.39,135.81|奈良県内でも大淀町などでなしを作る。吉野川周辺は、林業だけでなく果樹の栽培も見られる。
"""
EXAM_NAME_ROWS = """
01|帯広の周りで、小麦・じゃがいも・てんさいの輪作がさかんな平野は？|十勝平野|とかちへいや|石狩平野|いしかりへいや|庄内平野|しょうないへいや
01|北海道の東部で、夏も涼しく、乳牛を育てる酪農がさかんな台地は？|根釧台地|こんせんだいち|下総台地|しもうさだいち|牧之原台地|まきのはらだいち
02|岩木山のふもとに果樹園が広がる、津軽地方の代表的な果物は？|りんご|りんご|桃|もも|さくらんぼ|さくらんぼ
02|平内町の沖でホタテガイの養殖がさかんな湾は？|陸奥湾|むつわん|松島湾|まつしまわん|英虞湾|あごわん
03|大船渡湾など、岩手県の入り江が多い東側の海岸は？|三陸海岸|さんりくかいがん|九十九里浜|くじゅうくりはま|越前海岸|えちぜんかいがん
03|盛岡などで、溶かした鉄を型に流して鉄瓶などを作る伝統工芸品は？|南部鉄器|なんぶてっき|金沢箔|かなざわはく|西陣織|にしじんおり
04|古川の周りで、水路を使った稲作がさかんな平野は？|大崎平野|おおさきへいや|庄内平野|しょうないへいや|秋田平野|あきたへいや
04|宮城県の、入り江や島が多くカキの養殖がさかんな湾は？|松島湾|まつしまわん|陸奥湾|むつわん|広島湾|ひろしまわん
05|秋田市周辺の水田地帯を流れ、日本海に注ぐ川は？|雄物川|おものがわ|最上川|もがみがわ|手取川|てどりがわ
05|米代川流域から能代へ運ばれ、建築材などに加工されてきた木は？|秋田杉|あきたすぎ|吉野杉|よしのすぎ|ヒノキ|ひのき
06|東根市周辺で、実が雨にぬれて割れないよう屋根を使って育てる果物は？|さくらんぼ|さくらんぼ|りんご|りんご|みかん|みかん
06|酒田市があり、最上川の下流に水田が広がる平野は？|庄内平野|しょうないへいや|秋田平野|あきたへいや|越後平野|えちごへいや
07|阿武隈川流域の福島盆地で、夏に出荷する代表的な果物は？|桃|もも|りんご|りんご|さくらんぼ|さくらんぼ
07|福島盆地の果樹栽培に対して、福島県の西側で稲作がさかんな盆地は？|会津盆地|あいづぼんち|山形盆地|やまがたぼんち|甲府盆地|こうふぼんち
08|鉾田市周辺でハウスなどを使って育てる、果肉が甘いウリの仲間は？|メロン|めろん|いちご|いちご|桃|もも
08|神栖市周辺にあり、掘り込み式の港を利用する工業地域は？|鹿島臨海工業地域|かしまりんかいこうぎょうちいき|京葉工業地域|けいようこうぎょうちいき|京浜工業地帯|けいひんこうぎょうちたい
09|真岡市周辺で、冬のハウス栽培でも出荷する赤い果実は？|いちご|いちご|メロン|めろん|桃|もも
09|栃木県南部にあり、自動車の組立工場が立地する町は？|上三川町|かみのかわまち|寄居町|よりいまち|嬬恋村|つまごいむら
10|嬬恋村で、夏の高原の涼しさを生かして出荷する代表的な野菜は？|キャベツ|きゃべつ|ねぎ|ねぎ|たまねぎ|たまねぎ
10|群馬県の南東部で、自動車の組立工場や部品工場が集まる市は？|太田市|おおたし|豊田市|とよたし|東大阪市|ひがしおおさかし
11|深谷市周辺で育て、首都圏に出荷する代表的な長い野菜は？|ねぎ|ねぎ|キャベツ|きゃべつ|たまねぎ|たまねぎ
11|埼玉県の内陸にあり、自動車工場が立地する町は？|寄居町|よりいまち|上三川町|かみのかわまち|小豆島町|しょうどしまちょう
12|八街市周辺で、花が咲いたあとに地中でさやが育つ作物は？|落花生（ピーナッツ）|らっかせい、ぴーなっつ|いちご|いちご|さつまいも|さつまいも
12|原油を大型船で運べる東京湾の千葉県側に、石油化学工場が集まる工業地域は？|京葉工業地域|けいようこうぎょうちいき|京浜工業地帯|けいひんこうぎょうちたい|鹿島臨海工業地域|かしまりんかいこうぎょうちいき
13|東京都心で出版社や新聞社の近くに発達した、文字や絵を紙に刷る工業は？|印刷業|いんさつぎょう|造船業|ぞうせんぎょう|鉄鋼業|てっこうぎょう
13|江戸川区ゆかりの、近い消費地に新鮮なうちに出荷する葉物野菜は？|小松菜|こまつな|たまねぎ|たまねぎ|だいこん|だいこん
14|川崎・横浜の臨海部を含み、鉄鋼や石油化学工場が集まる工業地帯は？|京浜工業地帯|けいひんこうぎょうちたい|京葉工業地域|けいようこうぎょうちいき|阪神工業地帯|はんしんこうぎょうちたい
14|三浦半島で、海に囲まれた温暖な冬を生かして出荷する代表的な根菜は？|だいこん|だいこん|ねぎ|ねぎ|キャベツ|きゃべつ
15|信濃川などの下流に、水はけを整えた水田が広がる平野は？|越後平野|えちごへいや|庄内平野|しょうないへいや|出雲平野|いずもへいや
15|金属製の食器や工具の地場産業で知られる、燕市と三条市周辺の呼び名は？|燕三条|つばめさんじょう|東濃|とうのう|西陣|にしじん
16|水田や屋敷林に囲まれた家が点在する散居村で知られる平野は？|砺波平野|となみへいや|庄内平野|しょうないへいや|讃岐平野|さぬきへいや
16|家庭に薬を預け、使った分の代金を受け取る売薬で知られる市は？|富山市|とやまし|鯖江市|さばえし|四日市市|よっかいちし
17|金沢で、金などを打ち延ばして薄い箔にする伝統工芸品は？|金沢箔|かなざわはく|南部鉄器|なんぶてっき|西陣織|にしじんおり
17|下流の扇状地に水田が広がり、加賀平野の用水に使われる川は？|手取川|てどりがわ|信濃川|しなのがわ|最上川|もがみがわ
18|福井県で、めがね枠を分業で作る地場産業で知られる市は？|鯖江市|さばえし|富山市|とやまし|多治見市|たじみし
18|福井県の港で水揚げされる雄のズワイガニの呼び名は？|越前がに|えちぜんがに|カツオ|かつお|ふぐ|ふぐ
19|勝沼周辺で育て、生食のほかワインにも加工する果物は？|ぶどう|ぶどう|りんご|りんご|みかん|みかん
19|笛吹市などが周辺にあり、水はけのよい土地に桃などの果樹園が広がる盆地は？|甲府盆地|こうふぼんち|福島盆地|ふくしまぼんち|山形盆地|やまがたぼんち
20|川上村の高原から、収穫後に冷やして夏に出荷する代表的な葉物野菜は？|レタス|れたす|ねぎ|ねぎ|小松菜|こまつな
20|長野県で、時計などの精密機械工業が発達した地域の中心にある湖は？|諏訪湖|すわこ|琵琶湖|びわこ|宍道湖|しんじこ
21|東濃の多治見・土岐などで作られてきた焼き物は？|美濃焼|みのやき|瀬戸焼|せとやき|有田焼|ありたやき
21|木材を加工する家具づくりがさかんな、岐阜県北部の地域は？|飛騨地方|ひだちほう|東濃地方|とうのうちほう|庄内地方|しょうないちほう
22|水はけのよい土地に茶畑が広がる、静岡県の台地は？|牧之原台地|まきのはらだいち|根釧台地|こんせんだいち|下総台地|しもうさだいち
22|静岡県の西部で、楽器やオートバイの工業が発達した市は？|浜松市|はままつし|豊田市|とよたし|四日市市|よっかいちし
23|愛知県で、自動車の組立工場や部品工場が多く集まる市は？|豊田市|とよたし|浜松市|はままつし|太田市|おおたし
23|愛知県の瀬戸市を中心に作られてきた焼き物は？|瀬戸焼|せとやき|美濃焼|みのやき|有田焼|ありたやき
24|志摩市にあり、入り江でアコヤガイを育てる真珠養殖がさかんな湾は？|英虞湾|あごわん|松島湾|まつしまわん|陸奥湾|むつわん
24|伊勢湾岸に石油化学工場が集まり、配管で工場同士がつながる市は？|四日市市|よっかいちし|浜松市|はままつし|豊田市|とよたし
25|湖東平野など、琵琶湖の周りに水田が広がる滋賀県で生産される米の総称は？|近江米|おうみまい|越後の米|えちごのこめ|秋田の米|あきたのこめ
25|海のない滋賀県で、ビワマスなどの漁業が行われる淡水の湖は？|琵琶湖|びわこ|宍道湖|しんじこ|諏訪湖|すわこ
26|京都府南部に産地があり、玉露や抹茶などでも知られる茶は？|宇治茶|うじちゃ|狭山茶|さやまちゃ|静岡茶|しずおかちゃ
26|京都で、先に染めた糸を織り合わせて帯などにする伝統工芸品は？|西陣織|にしじんおり|南部鉄器|なんぶてっき|金沢箔|かなざわはく
27|大阪・神戸を中心とし、堺の臨海部も含む工業地帯は？|阪神工業地帯|はんしんこうぎょうちたい|京浜工業地帯|けいひんこうぎょうちたい|中京工業地帯|ちゅうきょうこうぎょうちたい
27|金属を削ったり曲げたりする工程を、得意分野の異なる町工場が分担する大阪府の市は？|東大阪市|ひがしおおさかし|鯖江市|さばえし|豊田市|とよたし
28|兵庫県で、岸壁を利用して造船所が発達した港は？|神戸港|こうべこう|鹿島港|かしまこう|長崎港|ながさきこう
28|淡路島の南部で、米の収穫後の田を使って育てる代表的な野菜は？|たまねぎ|たまねぎ|キャベツ|きゃべつ|レタス|れたす
29|奈良県の吉野川上流で、建築材として長く育ててきた代表的な木は？|吉野杉|よしのすぎ|秋田杉|あきたすぎ|松|まつ
29|奈良県の五條市周辺で、日当たりのよい斜面の果樹園に育つ秋の果物は？|柿|かき|さくらんぼ|さくらんぼ|桃|もも
30|有田川流域の、日当たりと水はけのよい段々畑で育つ果物は？|みかん|みかん|ぶどう|ぶどう|りんご|りんご
30|みなべ・田辺で育て、塩漬けや天日干しにして保存食にする果実は？|梅|うめ|桃|もも|なし|なし
31|鳥取県の倉吉市などで栽培される「二十世紀」は何の果物？|なし（梨）|なし|桃|もも|りんご|りんご
31|鳥取市の福部地区で、水はけのよい砂丘地を利用して育てる作物は？|らっきょう|らっきょう|たまねぎ|たまねぎ|落花生|らっかせい
32|川の水と海水が混ざり、しじみ漁がさかんな島根県の湖は？|宍道湖|しんじこ|琵琶湖|びわこ|諏訪湖|すわこ
32|斐伊川の下流にあり、水田が広がる島根県の平野は？|出雲平野|いずもへいや|越後平野|えちごへいや|庄内平野|しょうないへいや
33|倉敷市にあり、製鉄・石油化学・自動車などの工場が周りに集まる港は？|水島港|みずしまこう|鹿島港|かしまこう|神戸港|こうべこう
33|岡山市周辺で、袋をかけて白い果皮に仕上げる桃は？|白桃|はくとう|びわ|びわ|なし|なし
34|広島市とその周辺で組み立てられ、完成品が港からも出荷される輸送機械は？|自動車|じどうしゃ|めがね枠|めがねわく|鉄瓶|てつびん
34|広島湾の波の穏やかな場所で、いかだからつるして育てる水産物は？|カキ|かき|わかめ|わかめ|のり|のり
35|山口県で、徳山湾岸に石油化学工場が集まる市は？|周南市|しゅうなんし|四日市市|よっかいちし|倉敷市|くらしきし
35|下関の南風泊市場に各地から集まり、取引される代表的な魚は？|ふぐ|ふぐ|カツオ|かつお|サバ|さば
36|神山町などで作られ、緑色の小さな実が料理に酸味を添えるかんきつは？|すだち|すだち|みかん|みかん|りんご|りんご
36|潮の流れを利用したわかめ養殖で知られ、徳島県と淡路島の間にある海峡は？|鳴門海峡|なるとかいきょう|関門海峡|かんもんかいきょう|津軽海峡|つがるかいきょう
37|香川県で、雨が少ない平野の水田に水を送るために使われてきた、まんのう町の大きな池は？|満濃池|まんのういけ|琵琶湖|びわこ|宍道湖|しんじこ
37|小麦粉をこねて麺にする、香川県の代表的な食べ物は？|讃岐うどん|さぬきうどん|ふなずし|ふなずし|水戸納豆|みとなっとう
38|八幡浜市周辺で日当たりのよい斜面を生かして育てる代表的なかんきつは？|みかん|みかん|すだち|すだち|ぶどう|ぶどう
38|愛媛県の瀬戸内海沿岸にあり、造船所が立ち並ぶ市は？|今治市|いまばりし|長崎市|ながさきし|神戸市|こうべし
39|安芸市周辺でハウスを使い、冬から春にも出荷する代表的な野菜は？|なす|なす|レタス|れたす|らっきょう|らっきょう
39|高知県の沖を流れ、カツオ漁と関わりが深い暖流は？|黒潮|くろしお|親潮|おやしお|リマン海流|りまんかいりゅう
40|筑豊の石炭や港の輸送を生かして明治時代に造られた官営の製鉄所は？|八幡製鉄所|やはたせいてつじょ|大分製鉄所|おおいたせいてつじょ|君津製鉄所|きみつせいてつじょ
40|福岡県の筑後地方で、ハウスで温度を調整して育てる代表的な赤い果実は？|いちご|いちご|梅|うめ|びわ|びわ
41|佐賀県の沿岸にあり、潮の満ち引きを利用したのり養殖がさかんな海は？|有明海|ありあけかい|宇和海|うわかい|オホーツク海|おほーつくかい
41|佐賀県で陶石を使って作り、伊万里の港からも運ばれた焼き物は？|有田焼|ありたやき|美濃焼|みのやき|瀬戸焼|せとやき
42|長崎市の茂木の温暖な斜面で育つ、大きな種がある橙色の果物は？|びわ|びわ|桃|もも|さくらんぼ|さくらんぼ
42|奥深い入り江を利用し、大型船を造って海へ出す施設が発達した長崎県の港は？|長崎港|ながさきこう|神戸港|こうべこう|鹿島港|かしまこう
43|熊本県で、野焼きなどで草原を手入れし、肉用牛を放牧する地域は？|阿蘇|あそ|根釧|こんせん|十勝|とかち
43|八代平野のハウスで育て、冬から春にも出荷される代表的な赤い実の野菜は？|トマト|とまと|いちご|いちご|ピーマン|ぴーまん
44|大分県の山あいで、クヌギの丸太に菌を植えて栽培するきのこは？|しいたけ|しいたけ|しめじ|しめじ|えのきたけ|えのきたけ
44|大分県の臨海部にあり、鉄鉱石を大型船で運べる製鉄所が面する湾は？|別府湾|べっぷわん|伊勢湾|いせわん|東京湾|とうきょうわん
45|宮崎平野で、冬の温暖な気候とハウスを利用し早く出荷する代表的な緑の野菜は？|ピーマン|ぴーまん|なす|なす|トマト|とまと
45|宮崎県の畜産で、卵をとるための鶏と区別し、肉用に育てる鶏の呼び名は？|ブロイラー|ぶろいらー|乳牛|にゅうぎゅう|肉牛|にくぎゅう
46|大隅半島などで育て、でんぷんや芋焼酎の原料にもなる作物は？|さつまいも|さつまいも|落花生|らっかせい|さとうきび|さとうきび
46|曽於市周辺などで育てられ、鹿児島県の代表的な豚として知られるのは？|黒豚|くろぶた|肉牛|にくぎゅう|ブロイラー|ぶろいらー
47|沖縄の暖かい気候を生かして育て、茎の汁から砂糖を作る作物は？|さとうきび|さとうきび|さつまいも|さつまいも|パイナップル|ぱいなっぷる
47|沖縄で海や歴史を目当てに来る旅行者に、宿泊や案内などを提供する産業は？|観光業|かんこうぎょう|造船業|ぞうせんぎょう|鉄鋼業|てっこうぎょう
"""

MAFF_REGIONAL_PROFILES = "https://www.maff.go.jp/j/kanbo/tiho/todouhuken_gaiyou2022.html"
FISH_STATISTICS = "https://www.jfa.maff.go.jp/j/kikaku/wpaper/r07_h/sankou/sankou_3_15.html"
MANUFACTURING_STATISTICS = "https://www.meti.go.jp/statistics/tyo/kkj/seizo_result.html"
CRAFT_PROFILES = "https://www.kanto.meti.go.jp/seisaku/chiiki_brand/index_densan.html"
TOPIC_SOURCES = {
    "01a": ("農林水産省｜十勝平野の農業", "https://www.maff.go.jp/j/nousin/sekkei/museum/m_siki/03_tokati/index.html"),
    "01b": ("TESTEA｜中学受験の北海道", "https://testea.net/chugaku-juken/tirihoxtukaidou/"),
    "04a": ("農林水産省｜大崎耕土", "https://www.maff.go.jp/j/nousin/kantai/giahs_3_092.html"),
    "07a": ("福島市｜桃・くだもの", "https://www.city.fukushima.fukushima.jp/kankounavi/contents/eat/11449.html"),
    "08c": ("農林水産省｜納豆", "https://www.maff.go.jp/j/keikaku/syokubunka/traditional-foods/menu/natto_ibaraki.html"),
    "12a": ("農林水産省｜千葉県の落花生", "https://www.maff.go.jp/j/keikaku/syokubunka/k_ryouri/search_menu/menu/yude_rakkasei_chiba.html"),
    "24a": ("志摩市｜真珠養殖", "https://www.city.shima.mie.jp/shisei/shi_no_shokai/shisei_yoran/1470808548377.html"),
    "25b": ("滋賀県｜琵琶湖の食文化・農水産物", "https://www.pref.shiga.lg.jp/biwako-system/18893.html"),
    "25c": ("滋賀県｜琵琶湖の食文化・農水産物", "https://www.pref.shiga.lg.jp/biwako-system/18893.html"),
    "30a": ("和歌山県｜有田みかんと石積みの段々畑", "https://www.pref.wakayama.lg.jp/prefg/000200/nagomi/w58/24/index.html"),
    "32a": ("島根県｜ヤマトシジミ", "https://www.pref.shimane.lg.jp/industry/suisan/shinkou/kawa_mizuumi/seibutu/yamatosi_jimi.html"),
    "13c": ("東京都｜都の統計", "https://www.toukei.metro.tokyo.lg.jp/"),
    "42a": ("長崎市｜長崎びわ", "https://www.city.nagasaki.lg.jp/page/2435.html"),
    "43a": ("農林水産省｜阿蘇の草原と農業", "https://www.maff.go.jp/j/nousin/kantai/giahs_3_040.html"),
}
TOPIC_ICONS = {
    "畑作":"root", "畑作・加工":"root", "稲作":"rice", "果樹":"fruit", "果樹・加工":"fruit",
    "茶":"tea", "畜産":"cow", "近郊農業":"leaf", "高原野菜":"leaf", "施設園芸":"greenhouse",
    "砂丘農業":"root", "農産物":"fruit", "漁業":"fish", "水産養殖":"shell",
    "内水面漁業":"fish", "水産流通":"fish",
}
EXAM_STORIES = {}
for row in EXAM_INDUSTRY_ROWS.strip().splitlines():
    pid, category, name, reading, locality, location, intro = row.split("|")
    stories = EXAM_STORIES.setdefault(pid, [])
    key = pid + chr(ord("a") + len(stories))
    if key in TOPIC_SOURCES:
        source_label, url = TOPIC_SOURCES[key]
    elif category in ("漁業", "水産養殖", "内水面漁業", "水産流通"):
        source_label, url = "水産庁｜都道府県別の漁業・養殖業", FISH_STATISTICS
    elif category in ("伝統工芸", "窯業"):
        source_label, url = "経済産業省｜伝統的工芸品", CRAFT_PROFILES
    elif "工業" in category:
        source_label, url = "経済産業省｜製造業の地域別統計", MANUFACTURING_STATISTICS
    elif category == "サービス業":
        source_label, url = "観光庁｜観光統計", "https://www.mlit.go.jp/kankocho/siryou/toukei/index.html"
    else:
        source_label, url = "農林水産省｜都道府県の農林水産業", MAFF_REGIONAL_PROFILES
    story = dict(key=key, name=name, reading=reading, category=category, intro=intro, source=url,
                 source_label=source_label, place={"label": locality, "point": project(pid, location)},
                 icon=TOPIC_ICONS.get(category))
    stories.append(story)


EXAM_QUESTIONS = {}
for row in EXAM_NAME_ROWS.strip().splitlines():
    pid, prompt, answer, reading, wrong1, reading1, wrong2, reading2 = row.split("|")
    questions = EXAM_QUESTIONS.setdefault(pid, [])
    index = len(questions)
    options = [(answer, reading), (wrong1, reading1), (wrong2, reading2)]
    labels = [name if "（" in name or re.fullmatch(r"[ぁ-ヿー]+", name)
              else f"{name}（{kana}）" for name, kana in options]
    skill = "map" if answer.endswith(("平野", "台地", "海岸", "浜", "湾", "川", "盆地",
                                       "湖", "地方", "海峡", "池", "海", "潮")) else "industry"
    questions.append(dict(
        id=f"geography.discovery.{pid}.name.{index + 1}", prompt=prompt,
        options=labels, readings=[kana for _, kana in options], correct="0", skill=skill,
        explanation=EXAM_STORIES[pid][index]["intro"],
    ))


# These prefectures' previous quiz answers named places. Ask about the product or work described in the study card.
INDUSTRY_QUIZ_QUESTIONS = {
    "01": (1, "根釧台地で、乳牛を育てて牛乳を作る仕事は？",
           ("酪農", "らくのう"), ("稲作", "いなさく"), ("造船業", "ぞうせんぎょう")),
    "04": (1, "宮城県の松島湾で、海につるして育てる貝は？",
           ("カキ", "かき"), ("シジミ", "しじみ"), ("アワビ", "あわび")),
    "16": (1, "富山市の売薬の伝統とつながりが深い工業は？",
           ("医薬品工業", "いやくひんこうぎょう"), ("造船業", "ぞうせんぎょう"), ("製鉄業", "せいてつぎょう")),
    "22": (0, "静岡県の牧之原台地で、葉を摘み取って加工する作物は？",
           ("茶", "ちゃ"), ("みかん", "みかん"), ("メロン", "めろん")),
    "24": (0, "三重県の英虞湾で、アコヤガイを育てて作るものは？",
           ("真珠", "しんじゅ"), ("干しのり", "ほしのり"), ("かつお節", "かつおぶし")),
    "32": (0, "島根県の宍道湖でとれる、川の水と海水が混ざる場所にすむ貝は？",
           ("ヤマトシジミ", "やまとしじみ"), ("アコヤガイ", "あこやがい"), ("ホタテガイ", "ほたてがい")),
}


def prefecture_prompt(name, prompt):
    if name == "東京都":
        prompt = prompt.replace("東京都心", "東京都の都心")
    return prompt if name in prompt else f"{name}について、{prompt}"


def prefecture_quiz(pid):
    info = PREFECTURE_INFO[pid]
    name = info["name"]
    region = region_of(pid)[0]
    others = sorted((other for other in PREFECTURE_INFO if other != pid),
                    key=lambda other: (region_of(other)[0] != region, abs(int(other) - int(pid))))

    def fact_question(field, skill, prompt, explanation):
        answer = info[field]
        choices = {answer: info[f"{field}_reading"]}
        for other in others:
            entry = PREFECTURE_INFO[other]
            choices.setdefault(entry[field], entry[f"{field}_reading"])
            if len(choices) == 3:
                break
        return dict(id=f"geography.discovery.{pid}.quiz3.{field}", prompt=prompt,
                    options=[f"{name}（{reading}）" for name, reading in choices.items()],
                    readings=list(choices.values()), correct="0", skill=skill, explanation=explanation)

    office = f"{name[-1]}庁所在地"
    capital = fact_question("capital", "capital", f"{name}の{office}はどこ？",
                            f"{name}の{office}は{info['capital']}です。")
    terrain = fact_question("land", "map", f"地図でたしかめた{name}の主な地形の名前は？",
                            f"{info['land']}は、この地図で学んだ{info['kind']}です。")
    if pid in INDUSTRY_QUIZ_QUESTIONS:
        story_index, prompt, *options = INDUSTRY_QUIZ_QUESTIONS[pid]
        industry = dict(prompt=prompt, options=[name if name == kana else f"{name}（{kana}）" for name, kana in options],
                        readings=[kana for _, kana in options], correct="0", skill="industry",
                        explanation=EXAM_STORIES[pid][story_index]["intro"])
    else:
        industry = next(q for q in EXAM_QUESTIONS[pid]
                        if q["skill"] == "industry"
                        and not q["options"][0].split("（", 1)[0].endswith(("市", "町", "村", "港"))
                        and q["options"][0].split("（", 1)[0] != "阿蘇")
    industry = {**industry, "id": f"geography.discovery.{pid}.quiz3.industry",
                "prompt": prefecture_prompt(name, industry["prompt"])}
    return [capital, terrain, industry]


RIVER_READINGS = dict(row.split(":") for row in """
九頭竜川:くずりゅうがわ 信濃川:しなのがわ 利根川:とねがわ 北上川:きたかみがわ 千代川:せんだいがわ
吉井川:よしいがわ 吉野川:よしのがわ 多摩川:たまがわ 大井川:おおいがわ 大和川:やまとがわ
大淀川:おおよどがわ 大野川:おおのがわ 天塩川:てしおがわ 天竜川:てんりゅうがわ 太田川:おおたがわ
宮川:みやがわ 富士川:ふじかわ 岩木川:いわきがわ 川内川:せんだいがわ 庄川:しょうがわ
手取川:てどりがわ 斐伊川:ひいかわ 旭川:あさひがわ 最上川:もがみがわ 木曽川:きそがわ
江の川:ごうのかわ 淀川:よどがわ 渡川:わたりがわ 熊野川:くまのがわ 球磨川:くまがわ
相模川:さがみがわ 矢作川:やはぎがわ 石狩川:いしかりがわ 筑後川:ちくごがわ 米代川:よねしろがわ
紀の川:きのかわ 肱川:ひじかわ 荒川:あらかわ 那珂川:なかがわ 阿武隈川:あぶくまがわ
阿賀野川:あがのがわ 雄物川:おものがわ 鬼怒川:きぬがわ 黒部川:くろべがわ
""".split())


for _area in VERIFIED_MAP.values():
    for _river in _area.get("rivers", []):
        _river.setdefault("reading", RIVER_READINGS.get(_river["name"], ""))

# Short explanations for the landform cards. Others fall back to climate, height or a map note.
LAND_NOTES = {
    "01": {
        "根釧台地": "北海道の東にある、広くて平らな台地です。夏でもすずしく霧が多いため、米づくりよりも牧草を育てて乳牛を飼う酪農に向いています。",
        "石狩川": "大雪山国立公園の石狩岳から流れ出し、石狩平野を通って日本海に注ぐ、北海道でいちばん長い川です。長さは約268キロメートルで、全国でも3番目に長い川です。",
        "天塩川": "北海道の北部を北へ流れ、日本海に注ぐ川です。長さは約256キロメートルで、北海道で2番目に長い川です。",
        "大雪山": "北海道のまん中にある、たくさんの山の集まりです。いちばん高い旭岳（2,291メートル）は、北海道でいちばん高い山です。",
        "利尻山": "北海道の北の海にうかぶ利尻島にある山（1,721メートル）です。島そのものが1つの火山でできていて、海の上に大きくそびえています。",
    },    "02": {
        "津軽平野": "青森県の西部、岩木川の流れにそって広がる平野です。米づくりがさかんで、まわりの山すそではりんごも育てられています。",
        "岩木川": "白神山地から流れ出し、津軽平野を通って十三湖から日本海に注ぐ、青森県のおもな川です。",
        "岩木山": "津軽平野に1つだけ高くそびえる、青森県でいちばん高い山です。形が整っていて、どこから見てもよく目立ちます。",
    },
    "03": {
        "北上川": "岩手県の北部から南へ流れ、宮城県を通って太平洋に注ぐ、東北地方でいちばん長い川です。長さは約249キロメートルです。",
        "岩手山": "盛岡市の北西にそびえる火山で、岩手県でいちばん高い山（2,038メートル）です。",
        "栗駒山": "岩手県・宮城県・秋田県の3つの県にまたがる火山です。秋の紅葉がとても美しい山です。",
    },
    "04": {
        "仙台平野": "宮城県の太平洋側に広がる、東北地方でいちばん大きな平野です。北上川や阿武隈川などが運んだ土でできていて、米づくりがさかんです。",
        "蔵王山": "宮城県と山形県のさかいにある火山の集まりです。山頂の近くには「お釜」とよばれる火口にできた湖があります。",
    },
    "05": {
        "横手盆地": "秋田県の内陸にある、山にかこまれた広い盆地です。雪がたくさんふりますが、雪どけ水と夏の暑さをいかして米づくりがさかんです。",
        "雄物川": "秋田県の南の山から北へ流れ、横手盆地や秋田平野を通って、秋田市で日本海に注ぐ川です。",
        "米代川": "秋田県の北部を西へ流れ、能代市で日本海に注ぐ川です。流域は秋田杉の産地として知られています。",
    },
    "06": {
        "山形盆地": "山形県のまん中にある、山にかこまれた盆地です。夏は暑く、昼と夜の気温の差が大きいので、さくらんぼなどの果物づくりがさかんです。",
        "最上川": "山形県だけを流れて日本海に注ぐ川です。1つの県だけを流れる川としては、日本でいちばん長い川です。",
        "月山": "山形県のまん中にある、なだらかな形の大きな火山（1,984メートル）です。夏まで雪が残ります。",
        "鳥海山": "山形県と秋田県のさかいにある火山（2,236メートル）で、東北地方で2番目に高い山です。",
    },
    "07": {
        "福島盆地": "福島県の北部にある、山にかこまれた盆地です。阿武隈川が流れ、水はけのよい土地と夏の暑さをいかして、桃などの果物づくりがさかんです。",
        "阿武隈川": "福島県の南部から北へ流れ、福島盆地を通って、宮城県で太平洋に注ぐ川です。",
        "磐梯山": "猪苗代湖の北にそびえる火山（1,816メートル）です。明治時代の大きな噴火で山の形が変わり、たくさんの湖や沼ができました。",
        "燧ヶ岳": "尾瀬にある火山で、東北地方でいちばん高い山（2,356メートル）です。",
    },    "08": {
        "霞ヶ浦": "茨城県の南東部にある、日本で2番目に大きい湖です。周りの低い土地では、レンコンづくりや漁業が行われています。",
        "那珂川": "栃木県の那須岳から流れ出し、茨城県を通って太平洋に注ぐ川です。アユがたくさんとれる川として知られています。",
        "筑波山": "関東平野にそびえる山（877メートル）で、頂上が男体山と女体山の2つに分かれています。",
    },
    "09": {
        "那須高原": "栃木県の北部、那須岳のふもとに広がる高原です。夏でもすずしく、牧場や観光地がたくさんあります。",
        "鬼怒川": "日光の山々から流れ出し、栃木県を南へ流れて、茨城県で利根川に合流する川です。",
        "那珂川": "那須岳から流れ出し、栃木県の東部を通って、茨城県で太平洋に注ぐ川です。",
        "男体山": "日光にある火山（2,486メートル）です。ふもとの中禅寺湖は、男体山の噴火で川がせき止められてできました。",
        "三本槍岳": "栃木県と福島県のさかいにある、那須岳の山々の中でいちばん高い山（1,917メートル）です。",
    },
    "10": {
        "嬬恋高原": "浅間山のふもとに広がる、標高が高くすずしい高原です。夏のすずしさをいかして、キャベツづくりがさかんです。",
        "利根川": "群馬県の北の山から流れ出し、関東平野を通って太平洋に注ぐ川です。流域の広さは日本でいちばんです。",
        "赤城山": "群馬県のまん中にある、すそ野の広い火山（1,828メートル）です。冬にふく冷たい「からっ風」は、赤城おろしとも呼ばれます。",
    },
    "11": {
        "利根川": "埼玉県の北のさかいを流れる、流域の広さが日本でいちばんの川です。まわりの平らな土地では、米や野菜づくりがさかんです。",
        "荒川": "秩父の山から流れ出し、長瀞の美しい谷を通って、埼玉県と東京都を流れ、東京湾に注ぐ川です。",
    },
    "12": {
        "九十九里浜": "千葉県の太平洋側に、約60キロメートルも続く長い砂浜の海岸です。",
        "大山": "千葉県鴨川市にある山です。ふもとには、山の斜面に小さな田んぼが階段のように並ぶ「大山千枚田」があります。",
    },
    "13": {
        "狭山丘陵": "東京都と埼玉県のさかいにある、緑の多い丘陵です。中には、水道の水をためる多摩湖や狭山湖があります。",
        "多摩川": "山梨県の山から流れ出し、東京都と神奈川県のさかいを通って東京湾に注ぐ川です。",
        "高尾山": "東京都の西部、八王子市にある山（599メートル）です。都心から近く、山登りを楽しむ人がとても多い山です。",
    },
    "14": {
        "相模湾": "神奈川県の南に広がる湾です。海岸ぞいには鎌倉や小田原などの町が並び、漁業もさかんです。",
        "相模川": "富士山のふもとの山中湖から流れ出し、神奈川県のまん中を通って相模湾に注ぐ川です。",
        "丹沢山": "神奈川県の北西部に連なる丹沢の山々の1つ（1,567メートル）です。",
        "箱根山": "神奈川県の南西部にある火山です。大昔の噴火でできた大きなくぼ地（カルデラ）の中に芦ノ湖があり、温泉も多くあります。",
    },    "15": {
        "越後平野": "新潟県の日本海側に広がる、信濃川と阿賀野川が運んだ土でできた広い平野です。日本有数の米どころです。",
        "信濃川": "長野県から新潟県へ流れ、新潟市で日本海に注ぐ、日本でいちばん長い川（約367キロメートル）です。長野県では千曲川と呼ばれます。",
        "阿賀野川": "福島県から流れてきて、越後平野を通って日本海に注ぐ、水の量がとても多い川です。",
        "妙高山": "新潟県の南西部にそびえる火山（2,454メートル）です。ふもとにはスキー場や温泉があります。",
    },
    "16": {
        "砺波平野": "富山県の西部にある、庄川がつくった扇状地の平野です。家が田んぼの中に散らばって建つ「散居村」の景色で知られています。",
        "庄川": "岐阜県の山から流れ出し、砺波平野を通って富山湾に注ぐ川です。",
        "黒部川": "北アルプスから流れ出し、深い谷の黒部峡谷をつくっている川です。急な流れをいかして、大きなダムや発電所があります。",
        "立山": "北アルプスにそびえる、富山県を代表する山（3,015メートル）です。海の向こうに立山連峰が見える景色が有名です。",
    },
    "17": {
        "河北潟": "金沢市の北にある湖です。むかしはもっと大きな潟で、一部をうめ立てて田畑がつくられました。",
        "手取川": "白山から流れ出し、加賀平野に扇状地をつくって日本海に注ぐ川です。",
        "白山": "石川県と岐阜県のさかいにある火山（2,702メートル）で、富士山・立山とならぶ「日本三名山」の1つです。",
    },
    "18": {
        "越前海岸": "福井県の日本海側に続く、岩が多く切り立った海岸です。冬には越前がにの漁が行われます。",
        "九頭竜川": "岐阜県とのさかいの山から流れ出し、福井平野を通って日本海に注ぐ、福井県でいちばん大きな川です。",
    },
    "19": {
        "甲府盆地": "山梨県のまん中にある、山にかこまれた盆地です。夏の暑さと水はけのよい扇状地をいかして、ぶどうや桃などの果物づくりがさかんです。",
        "富士川": "甲府盆地から南へ流れ、静岡県で駿河湾に注ぐ、流れの速い川です。",
        "富士山": "山梨県と静岡県のさかいにそびえる、日本でいちばん高い山（3,776メートル）です。山梨県側のふもとには富士五湖があります。",
        "赤岳": "長野県と山梨県のさかいにある、八ヶ岳の山々の中でいちばん高い山（2,899メートル）です。",
    },
    "20": {
        "千曲川": "長野県を北へ流れる川で、新潟県に入ると信濃川と名前が変わります。流域には盆地が多く、りんごなどの果物づくりがさかんです。",
        "槍ヶ岳": "北アルプスにある、やりの先のようにとがった山頂が目印の山（3,180メートル）です。",
    },
    "21": {
        "長良川": "岐阜県の山から流れ出し、岐阜市を通って伊勢湾に注ぐ、水がきれいな川です。鵜飼いという伝統的な漁が行われます。",
        "木曽川": "長野県の山から流れ出し、岐阜県と愛知県のさかいを通って伊勢湾に注ぐ川です。濃尾平野をうるおしています。",
        "乗鞍岳": "岐阜県と長野県のさかいにある火山（3,026メートル）です。",
        "白山": "岐阜県と石川県のさかいにある火山（2,702メートル）で、富士山・立山とならぶ「日本三名山」の1つです。",
    },
    "22": {
        "牧之原台地": "静岡県の大井川の西に広がる台地です。水はけと日当たりがよく、日本有数の茶の産地になっています。",
        "大井川": "南アルプスから流れ出し、静岡県を南へ流れて駿河湾に注ぐ川です。江戸時代には橋がなく、人や荷物は川を歩いてわたりました。",
        "天竜川": "長野県の諏訪湖から流れ出し、静岡県の浜松市を通って太平洋に注ぐ川です。",
        "富士山": "静岡県と山梨県のさかいにそびえる、日本でいちばん高い山（3,776メートル）です。",
        "間ノ岳": "南アルプスにある山（3,190メートル）で、日本で3番目に高い山の1つです。",
    },
    "23": {
        "渥美半島": "愛知県の南東部に細長くのびる半島です。暖かい気候と用水をいかして、花やキャベツなどの農業がさかんです。",
        "矢作川": "長野県の山から流れ出し、豊田市などを通って三河湾に注ぐ川です。",
        "茶臼山": "愛知県と長野県のさかいにある、愛知県でいちばん高い山（1,416メートル）です。",
    },    "24": {
        "英虞湾": "志摩半島にある、入り江が多く入り組んだ湾です。波がおだやかで、真珠の養殖がさかんです。",
        "宮川": "大台ヶ原山のあたりから流れ出し、伊勢市を通って伊勢湾に注ぐ、水がきれいな川です。",
        "御在所山": "三重県と滋賀県のさかいにある鈴鹿山脈の山です。ロープウェイで山の上まで行けます。",
    },
    "25": {
        "琵琶湖": "滋賀県のまん中にある、日本でいちばん大きな湖です。近畿地方の人たちの大切な水源で、「近畿の水がめ」と呼ばれます。",
        "伊吹山": "滋賀県と岐阜県のさかいにある、滋賀県でいちばん高い山です。冬は雪が多く、夏は花畑が広がります。",
        "比叡山": "滋賀県と京都府のさかいにある山です。山の上には延暦寺という古いお寺があります。",
    },
    "26": {
        "宇治川": "琵琶湖から流れ出した瀬田川が、京都府に入ると宇治川と呼ばれます。のちに淀川になって大阪湾に注ぎます。",
    },
    "27": {
        "大阪平野": "淀川や大和川が運んだ土でできた平野です。大阪市などの大きな町があり、たくさんの人がくらしています。",
        "淀川": "琵琶湖から流れ出し、京都府を通って大阪湾に注ぐ川です。大阪の人たちの水道の水にも使われています。",
    },
    "28": {
        "淡路島": "瀬戸内海でいちばん大きな島です。明石海峡大橋で神戸と、大鳴門橋で徳島県とつながっています。",
        "六甲山": "神戸市の町の北側に、東西に連なる山々です。山の上からは神戸の町と大阪湾が見わたせます。",
    },
    "29": {
        "吉野川": "奈良県の山から流れ出し、和歌山県に入ると紀の川と名前が変わる川です。",
        "大和川": "奈良盆地の水を集めて西へ流れ、大阪府を通って大阪湾に注ぐ川です。",
        "熊野川": "奈良県の山深いところを流れ（十津川）、和歌山県と三重県のさかいを通って太平洋に注ぐ川です。",
        "大台ヶ原山": "奈良県と三重県のさかいにある山です。日本でもとくに雨が多いところで、森がしげっています。",
    },
    "30": {
        "有田川": "和歌山県の中部を西へ流れ、紀伊水道に注ぐ川です。川ぞいの日当たりのよい山の斜面で、みかんづくりがさかんです。",
        "紀の川": "奈良県の吉野川が和歌山県に入って紀の川となり、和歌山市で紀伊水道に注ぎます。",
    },
    "31": {
        "鳥取砂丘": "日本海の海岸に広がる、日本でとても大きな砂丘です。風が砂を運んで、もようをつくります。",
        "千代川": "中国山地から流れ出し、鳥取市を通って日本海に注ぐ、鳥取県東部の大きな川です。鳥取砂丘の砂の多くはこの川が運びました。",
        "大山": "鳥取県の西部にある、中国地方でいちばん高い山です。見る方向によって形がちがい、「伯耆富士」とも呼ばれます。",
    },
    "32": {
        "宍道湖": "松江市の西にある、海水と淡水がまじった湖（汽水湖）です。ヤマトシジミがたくさんとれます。夕日がきれいなことでも有名です。",
        "斐伊川": "中国山地から流れ出し、出雲平野をつくって宍道湖に注ぐ川です。",
        "三瓶山": "島根県のまん中あたりにある火山です。ふもとには草原が広がり、牛が放牧されています。",
    },
    "33": {
        "岡山平野": "岡山県の南部、瀬戸内海に面して広がる平野です。むかし海をうめ立てた土地も多く、米や果物がつくられています。",
        "旭川": "中国山地から流れ出し、岡山市のまん中を通って瀬戸内海に注ぐ川です。岡山城のすぐそばを流れます。",
        "吉井川": "岡山県の東部を南へ流れ、瀬戸内海に注ぐ川です。旭川・高梁川とならぶ岡山県の大きな川の1つです。",
    },
    "34": {
        "広島湾": "広島市の南にある、島が多くおだやかな湾です。カキの養殖がさかんで、宮島もこの湾にあります。",
        "太田川": "中国山地から流れ出し、広島市でいくつもの川に分かれて広島湾に注ぎます。川が運んだ土で広島の町（三角州）ができました。",
        "江の川": "広島県から島根県へ流れて日本海に注ぐ、中国地方でいちばん長い川です。",
    },
    "35": {
        "関門海峡": "本州（山口県下関市）と九州（福岡県北九州市）の間にある、せまい海峡です。関門橋やトンネルで結ばれています。",
    },
    "36": {
        "吉野川": "高知県の山から流れ出し、徳島県を東へ流れて紀伊水道に注ぐ、四国でいちばん大きな川です。「四国三郎」と呼ばれます。",
        "剣山": "徳島県の西部にある、四国で2番目に高い山です。山の上はなだらかな草原になっています。",
    },
    "37": {
        "讃岐平野": "香川県の北部、瀬戸内海に面して広がる平野です。雨が少ないので、むかしからたくさんのため池がつくられてきました。",
    },
    "38": {
        "宇和海": "愛媛県の南西部にある海です。入り組んだリアス海岸で波がおだやかなので、真珠や魚の養殖がさかんです。",
        "肱川": "愛媛県の西部を流れ、大洲市を通って伊予灘に注ぐ川です。秋から冬の朝には「肱川あらし」という霧が海へ流れ出します。",
        "石鎚山": "愛媛県にある、西日本でいちばん高い山（1,982メートル）です。むかしから信仰の山として知られています。",
    },
    "39": {
        "高知平野": "高知県のまん中、太平洋に面した平野です。冬でもあたたかい気候をいかして、ハウスで野菜を早い時期に育てています。",
        "渡川": "高知県の西部を流れて太平洋に注ぐ川で、ふつうは「四万十川」と呼ばれます。大きなダムがなく、水がきれいなことで有名です。",
        "吉野川": "高知県の山から流れ出す川です。このあと徳島県に入り、大歩危・小歩危の谷を通って紀伊水道に注ぎます。",
    },
    "40": {
        "筑後平野": "筑後川の下流に広がる、九州でいちばん大きな平野です。米や麦、いちごなどがつくられています。",
        "筑後川": "阿蘇のあたりから流れ出し、筑後平野を通って有明海に注ぐ、九州でいちばん大きな川です。「筑紫次郎」と呼ばれます。",
        "英彦山": "福岡県と大分県のさかいにある山です。むかしから修験道という山の修行の場所として知られています。",
    },
    "41": {
        "有明海": "佐賀県・福岡県・熊本県・長崎県にかこまれた海です。潮の満ち引きがとても大きく、引き潮のときには広い干潟があらわれます。",
    },
    "42": {
        "九十九島": "佐世保市の沖に、たくさんの小さな島が集まっているところです。島の数は200をこえます。",
        "雲仙岳": "島原半島のまん中にある火山です。1990年から噴火が続き、平成新山という新しい山ができました。",
    },
    "43": {
        "球磨川": "熊本県の南部を流れて八代海に注ぐ川です。流れが速く、日本三大急流の1つとされています。",
        "阿蘇山": "熊本県の北東部にある火山です。大昔の大噴火でできた、世界でも大きなくぼ地（カルデラ）があり、その中に町や田畑があります。",
    },
    "44": {
        "国東半島": "大分県の北東部に、丸く突き出た半島です。まん中に山があり、そこから川が放射状に流れています。",
        "大野川": "くじゅう連山や祖母山のあたりから流れ出し、大分市で別府湾に注ぐ川です。",
        "くじゅう連山": "大分県の西部に連なる火山の山々です。九州本土でいちばん高い中岳があります。",
        "英彦山": "大分県と福岡県のさかいにある山です。むかしから修験道という山の修行の場所として知られています。",
    },
    "45": {
        "宮崎平野": "宮崎県の東部、太平洋に面した平野です。冬でもあたたかく日ざしが強いので、ピーマンなどを早い時期に育てています。",
        "大淀川": "鹿児島県から流れ出し、宮崎市を通って太平洋に注ぐ、宮崎県でいちばん大きな川です。",
        "霧島山": "宮崎県と鹿児島県のさかいに、いくつもの火山が集まっている山々です。新燃岳などが今も活動しています。",
        "祖母山": "宮崎県と大分県のさかいにある山です。深い森が広がっています。",
    },
    "46": {
        "薩摩半島": "鹿児島県の西側にある半島です。南のはしには「薩摩富士」と呼ばれる開聞岳があります。",
        "川内川": "熊本県から流れ出し、鹿児島県の北部を西へ流れて東シナ海に注ぐ、鹿児島県でいちばん大きな川です。",
    },
    "47": {
        "沖縄本島": "沖縄県でいちばん大きな島です。1年じゅうあたたかく、まわりにはさんご礁の海が広がっています。",
    },
}

LAND_NOTES.setdefault("10", {}).update({
    "榛名山": "前橋市の西にある火山（1,449メートル）です。山の上には榛名湖があります。",
    "妙義山": "群馬県の西部にある、ごつごつした岩の山（1,104メートル）です。日本三大奇景のひとつに数えられています。",
})
LAND_NOTES.setdefault("46", {}).update({
    "桜島": "鹿児島湾にうかぶ火山（1,117メートル）です。今も噴火をくり返していて、町に灰がふることもあります。",
})
for _pid, _notes in EMBLEM_LANDFORMS.items():
    for _name, _emblem_note in _notes.items():
        LAND_NOTES[_pid][_name] = (LAND_NOTES[_pid].get(_name, "") + _emblem_note).strip()


def quiz_label(name, reading):
    return name if not reading or name == reading or "（" in name or re.fullmatch(r"[ぁ-ヿー]+", name) else f"{name}（{reading}）"


def prefecture_question_pool(pid, base):
    """Every landform and industry shown for the prefecture can be asked; the app rotates them."""
    info = PREFECTURE_INFO[pid]
    name = info["name"]
    region = region_of(pid)[0]
    others = sorted((other for other in PREFECTURE_INFO if other != pid),
                    key=lambda other: (region_of(other)[0] != region, abs(int(other) - int(pid))))
    capital, terrain, industry = base
    rivers = [r for r in VERIFIED_MAP[pid]["rivers"] if r["name"] in CORE_RIVERS and r["name"] != info["land"]]
    peaks = [p for p in VERIFIED_MAP[pid]["peaks"] if p["name"] in CORE_PEAKS and p["name"] != info["land"]]
    own_rivers = {r["name"] for r in VERIFIED_MAP[pid]["rivers"]}
    own_peaks = {p["name"] for p in VERIFIED_MAP[pid]["peaks"]}

    def feature_question(code, index, kind, feature, reading, other_features, explanation):
        choices = {feature: reading}
        for other in others:
            for item, item_reading in other_features(other):
                choices.setdefault(item, item_reading)
                if len(choices) == 3:
                    break
            if len(choices) == 3:
                break
        return dict(id=f"geography.discovery.{pid}.quiz3.{code}.{index}",
                    prompt=f"{name}の地図にあった{kind}は？",
                    options=[quiz_label(n, r) for n, r in choices.items()], readings=list(choices.values()),
                    correct="0", skill="map", explanation=explanation)

    map_pool = [terrain]
    seen = set()
    for index, river in enumerate(rivers, 1):
        if river["name"] in seen:
            continue
        seen.add(river["name"])
        map_pool.append(feature_question("river", index, "川", river["name"], RIVER_READINGS.get(river["name"], ""),
            lambda other: [(r["name"], RIVER_READINGS.get(r["name"], "")) for r in VERIFIED_MAP[other]["rivers"]
                           if r["name"] in CORE_RIVERS and r["name"] not in own_rivers],
            f"{river['name']}は、{name}の地図で青い線で示した川です。"))
    for index, peak in enumerate(peaks, 1):
        if peak["name"] in seen:
            continue
        seen.add(peak["name"])
        map_pool.append(feature_question("peak", index, "山", peak["name"], peak.get("reading", ""),
            lambda other: [(p["name"], p.get("reading", "")) for p in VERIFIED_MAP[other]["peaks"]
                           if p["name"] in CORE_PEAKS and p["name"] not in own_peaks],
            f"{peak['name']}は、{name}の地図で山のマークで示した山です。"))

    stories = EXAM_STORIES[pid]
    if pid in INDUSTRY_QUIZ_QUESTIONS:
        covered = INDUSTRY_QUIZ_QUESTIONS[pid][0]
    else:
        covered = next((i for i, q in enumerate(EXAM_QUESTIONS[pid])
                        if q["explanation"] == industry["explanation"]), None)
    industry_pool = [industry]
    own_names = {story["name"] for story in stories}
    for index, story in enumerate(stories):
        if index == covered:
            continue
        choices = {story["name"]: story["reading"]}
        for other in others:
            for item in EXAM_STORIES[other]:
                if item["category"] != story["category"] and item["name"] not in own_names:
                    choices.setdefault(item["name"], item["reading"])
                    break
            if len(choices) == 3:
                break
        industry_pool.append(dict(
            id=f"geography.discovery.{pid}.quiz3.industry.{index + 1}",
            prompt=prefecture_prompt(name, f"{story['place']['label']}で、地図で学んだ産業・特産品は？"),
            options=[quiz_label(n, r) for n, r in choices.items()], readings=list(choices.values()),
            correct="0", skill="industry", explanation=story["intro"]))
    emblem_choices, kinds = [pid], {EMBLEM_QUIZ[pid][2]}
    for other in others:
        if EMBLEM_QUIZ[other][2] not in kinds:
            emblem_choices.append(other)
            kinds.add(EMBLEM_QUIZ[other][2])
        if len(emblem_choices) == 3:
            break
    emblem = dict(id=f"geography.discovery.{pid}.quiz4.emblem", prompt="このマークは、何を表している？",
                  options=[quiz_label(*EMBLEM_QUIZ[other][:2]) for other in emblem_choices],
                  readings=[EMBLEM_QUIZ[other][1] for other in emblem_choices],
                  correct="0", skill="emblem", image="emblem", explanation=EMBLEM_MEANINGS[pid])
    return {"capital": [capital], "emblem": [emblem], "map": map_pool, "industry": industry_pool}


def emblem_label(name, pid=None):
    if pid in EMBLEM_NAMES:
        return EMBLEM_NAMES[pid][0]
    return name[-1] + "章"


def emblem_reading(name, pid=None):
    if pid in EMBLEM_NAMES:
        return EMBLEM_NAMES[pid][1]
    return {"都": "としょう", "道": "どうしょう", "府": "ふしょう"}.get(name[-1], "けんしょう")


def quiz_question(pid, index, ident, skills=QUIZ_SKILLS):
    pool = DISCOVERY[pid]["question_pool"][skills[index]]
    for question in pool:
        if question["id"] == ident:
            return question
    raise ValueError("invalid question")


# Photos of the landforms and industries introduced for each prefecture (Wikimedia Commons, credited).
FEATURE_PHOTOS = {
    "01": {
        "根釧台地": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fd/Konsen_Plateau.JPG/960px-Konsen_Plateau.JPG", "page": "https://commons.wikimedia.org/wiki/File:Konsen_Plateau.JPG", "caption": "武佐岳から見た根釧台地", "credit": "写真：Highten31／CC BY-SA 3.0（Wikimedia Commons）"},
        "石狩川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/15/Ishikari-gawa-at-shintosukawa.jpg/960px-Ishikari-gawa-at-shintosukawa.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ishikari-gawa-at-shintosukawa.jpg", "caption": "新十津川町付近の石狩川", "credit": "写真：SN74LS00／CC BY-SA 3.0（Wikimedia Commons）"},
        "天塩川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6e/Teshio_River-01.jpg/960px-Teshio_River-01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Teshio_River-01.jpg", "caption": "列車から見た天塩川", "credit": "写真：Tnk3a／CC BY-SA 3.0（Wikimedia Commons）"},
        "大雪山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/52/140724_Asahi-dake_and_Sugatami-no-ike_Hokkaido_Japan01bs3.jpg/960px-140724_Asahi-dake_and_Sugatami-no-ike_Hokkaido_Japan01bs3.jpg", "page": "https://commons.wikimedia.org/wiki/File:140724_Asahi-dake_and_Sugatami-no-ike_Hokkaido_Japan01bs3.jpg", "caption": "大雪山の最高峰・旭岳と姿見の池", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
        "利尻山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3a/Mt_Rishiri.jpg/960px-Mt_Rishiri.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt_Rishiri.jpg", "caption": "利尻島にそびえる利尻山", "credit": "写真：Japanexperterna.se／CC BY-SA 3.0（Wikimedia Commons）"},
        "十勝平野の畑作": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/69/Tokachi_Plain_aerial_view_near_Obihiro_Hokkaido.jpg/960px-Tokachi_Plain_aerial_view_near_Obihiro_Hokkaido.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tokachi_Plain_aerial_view_near_Obihiro_Hokkaido.jpg", "caption": "空から見た帯広市付近の十勝平野の畑", "credit": "写真：T.Kiya／CC BY-SA 2.0（Wikimedia Commons）"},
        "根釧台地の酪農": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/ff/%E6%AD%A6%E4%BD%90%E5%B2%B3%E3%81%A8%E7%89%9B_-_Mount_Musa_with_cows_-_panoramio.jpg/960px-%E6%AD%A6%E4%BD%90%E5%B2%B3%E3%81%A8%E7%89%9B_-_Mount_Musa_with_cows_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%AD%A6%E4%BD%90%E5%B2%B3%E3%81%A8%E7%89%9B_-_Mount_Musa_with_cows_-_panoramio.jpg", "caption": "中標津町の牧草地で草を食べる乳牛", "credit": "写真：shinohal／CC BY-SA 3.0（Wikimedia Commons）"},
        "石狩平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c0/Takikawa_view_from_glider.jpg/960px-Takikawa_view_from_glider.jpg", "page": "https://commons.wikimedia.org/wiki/File:Takikawa_view_from_glider.jpg", "caption": "滝川市の上空から見た石狩川と色づいた田んぼ", "credit": "写真：Soica2001／パブリックドメイン（Wikimedia Commons）"},
        "ホタテガイ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/Japan_sea_animal%2C_Ezo_giant_scallop_%28Mizuhopecten_yessoensis%29_%2815152229484%29.jpg/960px-Japan_sea_animal%2C_Ezo_giant_scallop_%28Mizuhopecten_yessoensis%29_%2815152229484%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Japan_sea_animal%2C_Ezo_giant_scallop_%28Mizuhopecten_yessoensis%29_%2815152229484%29.jpg", "caption": "生きているホタテガイ", "credit": "写真：harum.koh／CC BY-SA 2.0（Wikimedia Commons）"},
    },
    "02": {
        "津軽平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/63/Find47_Aomori-Golden_carpet_and_Mt._Iwaki-m.jpg/960px-Find47_Aomori-Golden_carpet_and_Mt._Iwaki-m.jpg", "page": "https://commons.wikimedia.org/wiki/File:Find47_Aomori-Golden_carpet_and_Mt._Iwaki-m.jpg", "caption": "色づいた田んぼの向こうにそびえる岩木山と津軽平野", "credit": "写真：mko294／CC BY 4.0（Wikimedia Commons）"},
        "岩木川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/42/Iwaki_River_Goshogawara.jpg/960px-Iwaki_River_Goshogawara.jpg", "page": "https://commons.wikimedia.org/wiki/File:Iwaki_River_Goshogawara.jpg", "caption": "五所川原市から見た岩木川", "credit": "写真：Bakkai／CC BY-SA 3.0（Wikimedia Commons）"},
        "岩木山": {"src": "https://upload.wikimedia.org/wikipedia/commons/d/d9/Iwakisan_02.jpg", "page": "https://commons.wikimedia.org/wiki/File:Iwakisan_02.jpg", "caption": "弘前市から見た岩木山", "credit": "写真：ak15／CC BY 3.0（Wikimedia Commons）"},
        "りんご": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/ca/Apple_orchard_and_Mt._Iwaki%2C_autumn_2018.jpg/960px-Apple_orchard_and_Mt._Iwaki%2C_autumn_2018.jpg", "page": "https://commons.wikimedia.org/wiki/File:Apple_orchard_and_Mt._Iwaki%2C_autumn_2018.jpg", "caption": "岩木山のふもとのりんご畑", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
        "ホタテガイ養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3d/Aomori_prefecture_Hiranai_town_Mutsu_Bay_scallops_IMG_6893.jpg/960px-Aomori_prefecture_Hiranai_town_Mutsu_Bay_scallops_IMG_6893.jpg", "page": "https://commons.wikimedia.org/wiki/File:Aomori_prefecture_Hiranai_town_Mutsu_Bay_scallops_IMG_6893.jpg", "caption": "陸奥湾（平内町）でとれたホタテガイ", "credit": "写真：あおもりくま／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "03": {
        "北上川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/Morioka_and_Mount_Iwate_and_River_Kitakami_in_May_2019.jpg/960px-Morioka_and_Mount_Iwate_and_River_Kitakami_in_May_2019.jpg", "page": "https://commons.wikimedia.org/wiki/File:Morioka_and_Mount_Iwate_and_River_Kitakami_in_May_2019.jpg", "caption": "盛岡市を流れる北上川と岩手山", "credit": "写真：Yuichi Shiraishi／CC BY-SA 4.0（Wikimedia Commons）"},
        "岩手山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/30/Mount_Iwate_seen_from_Shiwa_Castle_202505.jpg/960px-Mount_Iwate_seen_from_Shiwa_Castle_202505.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Iwate_seen_from_Shiwa_Castle_202505.jpg", "caption": "盛岡市の志波城跡から見た岩手山", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
        "栗駒山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/77/%E5%90%8D%E6%AE%8B%E3%83%B6%E5%8E%9F%E3%81%8B%E3%82%89%E3%81%AE%E9%A0%88%E5%B7%9D%E5%B2%B3%EF%BC%88%E6%A0%97%E9%A7%92%E5%B1%B1%EF%BC%89_Peak_Sukawa%28Mt._Kurikoma%29_from_Nagoriga-hara_marsh_-_panoramio.jpg/960px-%E5%90%8D%E6%AE%8B%E3%83%B6%E5%8E%9F%E3%81%8B%E3%82%89%E3%81%AE%E9%A0%88%E5%B7%9D%E5%B2%B3%EF%BC%88%E6%A0%97%E9%A7%92%E5%B1%B1%EF%BC%89_Peak_Sukawa%28Mt._Kurikoma%29_from_Nagoriga-hara_marsh_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%90%8D%E6%AE%8B%E3%83%B6%E5%8E%9F%E3%81%8B%E3%82%89%E3%81%AE%E9%A0%88%E5%B7%9D%E5%B2%B3%EF%BC%88%E6%A0%97%E9%A7%92%E5%B1%B1%EF%BC%89_Peak_Sukawa%28Mt._Kurikoma%29_from_Nagoriga-hara_marsh_-_panoramio.jpg", "caption": "名残ヶ原から見た栗駒山", "credit": "写真：Tomofumi Sato／CC BY-SA 3.0（Wikimedia Commons）"},
        "わかめ養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9e/CSIRO_ScienceImage_952_Undaria_pinnatifida_Japanese_kelp.jpg/960px-CSIRO_ScienceImage_952_Undaria_pinnatifida_Japanese_kelp.jpg", "page": "https://commons.wikimedia.org/wiki/File:CSIRO_ScienceImage_952_Undaria_pinnatifida_Japanese_kelp.jpg", "caption": "海藻のわかめ（撮影は日本以外）", "credit": "写真：CSIRO／CC BY 3.0（Wikimedia Commons）"},
        "南部鉄器": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/df/Nambu_Tetsubin.jpg/960px-Nambu_Tetsubin.jpg", "page": "https://commons.wikimedia.org/wiki/File:Nambu_Tetsubin.jpg", "caption": "南部鉄器の鉄びん", "credit": "写真：Misakubo／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "04": {
        "仙台平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/43/20090719%E4%BB%99%E5%8F%B0%E5%B9%B3%E9%87%8E.jpg/960px-20090719%E4%BB%99%E5%8F%B0%E5%B9%B3%E9%87%8E.jpg", "page": "https://commons.wikimedia.org/wiki/File:20090719%E4%BB%99%E5%8F%B0%E5%B9%B3%E9%87%8E.jpg", "caption": "空から見た仙台平野（手前は仙台空港）", "credit": "写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）"},
        "蔵王山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f3/Mount_Za%C5%8D_and_Sakura_01.jpg/960px-Mount_Za%C5%8D_and_Sakura_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Za%C5%8D_and_Sakura_01.jpg", "caption": "白石川の桜並木と雪の蔵王山", "credit": "写真：ChampagneFight／パブリックドメイン（Wikimedia Commons）"},
        "大崎平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/1/18/%C5%8Csaki_K%C5%8Ddo.jpeg", "page": "https://commons.wikimedia.org/wiki/File:%C5%8Csaki_K%C5%8Ddo.jpeg", "caption": "大崎市古川付近の田んぼ（大崎耕土）", "credit": "写真：Indiana jo／CC0（Wikimedia Commons）"},
        "カキ養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/bf/Matsushima_%282005%29_17.jpg/960px-Matsushima_%282005%29_17.jpg", "page": "https://commons.wikimedia.org/wiki/File:Matsushima_%282005%29_17.jpg", "caption": "松島湾のカキの養殖いかだ", "credit": "写真：LBM1948／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "05": {
        "横手盆地": {"src": "https://upload.wikimedia.org/wikipedia/commons/b/b0/Yokote_Basin_Relief_Map%2C_SRTM-1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Yokote_Basin_Relief_Map%2C_SRTM-1.jpg", "caption": "色で高さを表した横手盆地の地形図（緑が低い土地）", "credit": "写真：Batholith／パブリックドメイン（Wikimedia Commons）"},
        "雄物川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7c/Omono_River_at_Yuwa%2C_Akita.jpg/960px-Omono_River_at_Yuwa%2C_Akita.jpg", "page": "https://commons.wikimedia.org/wiki/File:Omono_River_at_Yuwa%2C_Akita.jpg", "caption": "秋田市雄和を流れる雄物川", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
        "米代川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2e/Yoneshiro_River_201911.jpg/960px-Yoneshiro_River_201911.jpg", "page": "https://commons.wikimedia.org/wiki/File:Yoneshiro_River_201911.jpg", "caption": "大きく曲がって流れる米代川（能代市二ツ井町）", "credit": "写真：Wc018／CC BY-SA 4.0（Wikimedia Commons）"},
        "秋田平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b5/Akita_Plain_and_Oga_Mountains_002.jpg/960px-Akita_Plain_and_Oga_Mountains_002.jpg", "page": "https://commons.wikimedia.org/wiki/File:Akita_Plain_and_Oga_Mountains_002.jpg", "caption": "秋田平野の田んぼ", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
        "秋田杉": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cb/Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg/960px-Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg", "caption": "米代川ぞいの秋田杉の林（能代市）", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "06": {
        "山形盆地": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d9/Yachiyo-dai-park_view_JIONJI_SAGAE_YAMAGATA2015.jpg/960px-Yachiyo-dai-park_view_JIONJI_SAGAE_YAMAGATA2015.jpg", "page": "https://commons.wikimedia.org/wiki/File:Yachiyo-dai-park_view_JIONJI_SAGAE_YAMAGATA2015.jpg", "caption": "寒河江市の公園から見た山形盆地", "credit": "写真：Tourisu-garin／パブリックドメイン（Wikimedia Commons）"},
        "最上川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8e/Tozawa_Mogami_Gorge_Of_Mogami_River_1.JPG/960px-Tozawa_Mogami_Gorge_Of_Mogami_River_1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Tozawa_Mogami_Gorge_Of_Mogami_River_1.JPG", "caption": "戸沢村の最上峡を流れる最上川", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
        "月山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ad/Gassan_%285693125340%29.jpg/960px-Gassan_%285693125340%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Gassan_%285693125340%29.jpg", "caption": "鶴岡市側から見た月山", "credit": "写真：Jun K／CC BY-SA 2.0（Wikimedia Commons）"},
        "鳥海山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/24/Mount_Ch%C5%8Dkai_%282017-05-19%29_-_Flickr.jpg/960px-Mount_Ch%C5%8Dkai_%282017-05-19%29_-_Flickr.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Ch%C5%8Dkai_%282017-05-19%29_-_Flickr.jpg", "caption": "南西から見た鳥海山", "credit": "写真：kyohei ito／CC BY-SA 2.0（Wikimedia Commons）"},
        "さくらんぼ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/39/%E5%93%81%E7%A8%AE%E4%BD%90%E8%97%A4%E9%8C%A6.JPG/960px-%E5%93%81%E7%A8%AE%E4%BD%90%E8%97%A4%E9%8C%A6.JPG", "page": "https://commons.wikimedia.org/wiki/File:%E5%93%81%E7%A8%AE%E4%BD%90%E8%97%A4%E9%8C%A6.JPG", "caption": "さくらんぼ（佐藤錦）", "credit": "写真：Qwert1234／CC BY-SA 4.0（Wikimedia Commons）"},
        "庄内平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a0/%E5%BA%84%E5%86%85%E5%B9%B3%E9%87%8E%EF%BC%9AShonai_Plains_-_panoramio.jpg/960px-%E5%BA%84%E5%86%85%E5%B9%B3%E9%87%8E%EF%BC%9AShonai_Plains_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%BA%84%E5%86%85%E5%B9%B3%E9%87%8E%EF%BC%9AShonai_Plains_-_panoramio.jpg", "caption": "山の上から見た庄内平野", "credit": "写真：purivve／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "07": {
        "福島盆地": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4f/Fukushima_Basin_from_Mt.Azuma-kofuji_01.jpg/960px-Fukushima_Basin_from_Mt.Azuma-kofuji_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Fukushima_Basin_from_Mt.Azuma-kofuji_01.jpg", "caption": "吾妻小富士から見た福島盆地", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "阿武隈川": {"src": "https://upload.wikimedia.org/wikipedia/commons/6/6b/Abukuma_River%2C_Fukushima_City%2C_Japan.JPG", "page": "https://commons.wikimedia.org/wiki/File:Abukuma_River%2C_Fukushima_City%2C_Japan.JPG", "caption": "福島市を流れる阿武隈川", "credit": "写真：Brian Adler／パブリックドメイン（Wikimedia Commons）"},
        "磐梯山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d4/Mt.Bandai_10.jpg/960px-Mt.Bandai_10.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Bandai_10.jpg", "caption": "磐梯山", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "燧ヶ岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/Mt.Hiuchigatake_17.jpg/960px-Mt.Hiuchigatake_17.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Hiuchigatake_17.jpg", "caption": "尾瀬沼から見た燧ヶ岳", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "桃": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/84/%E3%82%82%E3%82%82_%282756080445%29.jpg/960px-%E3%82%82%E3%82%82_%282756080445%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E3%82%82%E3%82%82_%282756080445%29.jpg", "caption": "箱に入った桃（撮影地は不明）", "credit": "写真：Tamaki Sono／CC BY 2.0（Wikimedia Commons）"},
        "会津盆地の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/%E4%BC%9A%E6%B4%A5%E7%9B%86%E5%9C%B0_%E4%BC%9A%E6%B4%A5%E8%8B%A5%E6%9D%BE_-_panoramio.jpg/960px-%E4%BC%9A%E6%B4%A5%E7%9B%86%E5%9C%B0_%E4%BC%9A%E6%B4%A5%E8%8B%A5%E6%9D%BE_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E4%BC%9A%E6%B4%A5%E7%9B%86%E5%9C%B0_%E4%BC%9A%E6%B4%A5%E8%8B%A5%E6%9D%BE_-_panoramio.jpg", "caption": "会津若松市付近の会津盆地の田んぼ", "credit": "写真：Arichika Taniguchi／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "08": {
        "霞ヶ浦": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/01/Lake_Kasumigaura_from_Kasumigaura_City_04.jpg/960px-Lake_Kasumigaura_from_Kasumigaura_City_04.jpg", "page": "https://commons.wikimedia.org/wiki/File:Lake_Kasumigaura_from_Kasumigaura_City_04.jpg", "caption": "かすみがうら市から見た霞ヶ浦", "credit": "写真：Σ64／CC BY 4.0（Wikimedia Commons）"},
        "那珂川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Naka_River_%28Tochigi_and_Ibaraki%29_11.jpg/960px-Naka_River_%28Tochigi_and_Ibaraki%29_11.jpg", "page": "https://commons.wikimedia.org/wiki/File:Naka_River_%28Tochigi_and_Ibaraki%29_11.jpg", "caption": "城里町を流れる那珂川", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "筑波山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2a/Mount_Tsukuba_seen_from_the_WSW_%282006%29.jpg/960px-Mount_Tsukuba_seen_from_the_WSW_%282006%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Tsukuba_seen_from_the_WSW_%282006%29.jpg", "caption": "西から見た筑波山", "credit": "写真：RESPITE／パブリックドメイン（Wikimedia Commons）"},
        "メロン": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f5/Asahi_Melons%2C_Hokota%2C_Ibaraki.jpg/960px-Asahi_Melons%2C_Hokota%2C_Ibaraki.jpg", "page": "https://commons.wikimedia.org/wiki/File:Asahi_Melons%2C_Hokota%2C_Ibaraki.jpg", "caption": "鉾田市でとれたメロン", "credit": "写真：Miyuki Meinaka／CC BY-SA 4.0（Wikimedia Commons）"},
        "鹿島臨海工業地域": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/80/Gasometer_in_Kashima_coastal_industrial_zone_01.jpg/960px-Gasometer_in_Kashima_coastal_industrial_zone_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Gasometer_in_Kashima_coastal_industrial_zone_01.jpg", "caption": "鹿島臨海工業地域のガスタンク", "credit": "写真：Ken OHYAMA／CC BY-SA 2.0（Wikimedia Commons）"},
        "水戸の納豆": {"src": "https://upload.wikimedia.org/wikipedia/commons/4/40/Natto_wrapped_in_straw.jpg", "page": "https://commons.wikimedia.org/wiki/File:Natto_wrapped_in_straw.jpg", "caption": "わらに包まれた納豆（わら納豆）", "credit": "写真：Bakkai／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "09": {
        "那須高原": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a3/20090321%E9%82%A3%E9%A0%88%E5%B2%B3.jpg/960px-20090321%E9%82%A3%E9%A0%88%E5%B2%B3.jpg", "page": "https://commons.wikimedia.org/wiki/File:20090321%E9%82%A3%E9%A0%88%E5%B2%B3.jpg", "caption": "空から見た那須岳と那須高原", "credit": "写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）"},
        "鬼怒川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d6/Tochigi%2C_Utsunomiya%2C_Kinu_river_%286243914032%29.jpg/960px-Tochigi%2C_Utsunomiya%2C_Kinu_river_%286243914032%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tochigi%2C_Utsunomiya%2C_Kinu_river_%286243914032%29.jpg", "caption": "宇都宮市を流れる鬼怒川", "credit": "写真：motoshi ohmori／CC BY 2.0（Wikimedia Commons）"},
        "那珂川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/71/Naka_River_%28Tochigi_and_Ibaraki%29_06.jpg/960px-Naka_River_%28Tochigi_and_Ibaraki%29_06.jpg", "page": "https://commons.wikimedia.org/wiki/File:Naka_River_%28Tochigi_and_Ibaraki%29_06.jpg", "caption": "茂木町を流れる那珂川", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "男体山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Mount_nantai_and_lake_chuzenji.jpg/960px-Mount_nantai_and_lake_chuzenji.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_nantai_and_lake_chuzenji.jpg", "caption": "南から見た男体山と中禅寺湖", "credit": "写真：Uraomote yamaneko／CC BY-SA 3.0（Wikimedia Commons）"},
        "三本槍岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f7/Sanbonyaridake_080811.JPG/960px-Sanbonyaridake_080811.JPG", "page": "https://commons.wikimedia.org/wiki/File:Sanbonyaridake_080811.JPG", "caption": "西から見た三本槍岳", "credit": "写真：Qwert1234／CC BY-SA 4.0（Wikimedia Commons）"},
        "いちご": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a7/%E3%81%A8%E3%81%A1%E3%81%8A%E3%81%A8%E3%82%81_2017_%2833281580752%29.jpg/960px-%E3%81%A8%E3%81%A1%E3%81%8A%E3%81%A8%E3%82%81_2017_%2833281580752%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E3%81%A8%E3%81%A1%E3%81%8A%E3%81%A8%E3%82%81_2017_%2833281580752%29.jpg", "caption": "栃木県で生まれたいちご「とちおとめ」", "credit": "写真：L1NDUS／CC BY 2.0（Wikimedia Commons）"},
        "自動車工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c2/Nissan_Motor_Tochigi_Plant_aerial_shot.jpg/960px-Nissan_Motor_Tochigi_Plant_aerial_shot.jpg", "page": "https://commons.wikimedia.org/wiki/File:Nissan_Motor_Tochigi_Plant_aerial_shot.jpg", "caption": "空から見た上三川町の自動車工場", "credit": "写真：ブルーノ・プラス／CC BY 4.0（Wikimedia Commons）"},
    },
    "10": {
        "嬬恋高原": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/98/%E6%B5%85%E9%96%93%E5%B1%B1%EF%BD%9E%E5%AC%AC%E6%81%8B%E6%9D%91%E3%81%8B%E3%82%89_-_panoramio.jpg/960px-%E6%B5%85%E9%96%93%E5%B1%B1%EF%BD%9E%E5%AC%AC%E6%81%8B%E6%9D%91%E3%81%8B%E3%82%89_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%B5%85%E9%96%93%E5%B1%B1%EF%BD%9E%E5%AC%AC%E6%81%8B%E6%9D%91%E3%81%8B%E3%82%89_-_panoramio.jpg", "caption": "嬬恋村の高原と浅間山", "credit": "写真：shinohal／CC BY-SA 3.0（Wikimedia Commons）"},
        "利根川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/02/261011_Tone_River_Maebashi_Japan03s3.jpg/960px-261011_Tone_River_Maebashi_Japan03s3.jpg", "page": "https://commons.wikimedia.org/wiki/File:261011_Tone_River_Maebashi_Japan03s3.jpg", "caption": "前橋市を流れる利根川", "credit": "写真：663highland／CC BY-SA 4.0（Wikimedia Commons）"},
        "赤城山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c7/MountAkagi.jpg/960px-MountAkagi.jpg", "page": "https://commons.wikimedia.org/wiki/File:MountAkagi.jpg", "caption": "南東から見た赤城山（手前は桐生市）", "credit": "写真：Javbw／CC BY-SA 3.0（Wikimedia Commons）"},
        "キャベツ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Tsumagoi_Cabbage%26Asamayama.JPG/960px-Tsumagoi_Cabbage%26Asamayama.JPG", "page": "https://commons.wikimedia.org/wiki/File:Tsumagoi_Cabbage%26Asamayama.JPG", "caption": "嬬恋村のキャベツ畑と浅間山", "credit": "写真：On-chan／CC BY-SA 3.0（Wikimedia Commons）"},
        "自動車工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/84/Subaru-Gunma-Main-Plant-2018032501.jpg/960px-Subaru-Gunma-Main-Plant-2018032501.jpg", "page": "https://commons.wikimedia.org/wiki/File:Subaru-Gunma-Main-Plant-2018032501.jpg", "caption": "太田市にある自動車工場の入り口", "credit": "写真：Hasec／CC0（Wikimedia Commons）"},
    },
    "11": {
        "利根川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d7/Kazo_Tone_River_From_Saitama_Bridge_1.JPG/960px-Kazo_Tone_River_From_Saitama_Bridge_1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Kazo_Tone_River_From_Saitama_Bridge_1.JPG", "caption": "埼玉大橋から見た利根川（加須市）", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
        "荒川": {"src": "https://upload.wikimedia.org/wikipedia/commons/a/a6/Nagatoro_Arakawa_Kanaisisuikankyou_1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Nagatoro_Arakawa_Kanaisisuikankyou_1.jpg", "caption": "長瀞町を流れる荒川", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
        "ねぎ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/JA%E3%81%B5%E3%81%8B%E3%82%84_%E6%B7%B1%E8%B0%B7%E3%81%AD%E3%81%8E_%284100531049%29.jpg/960px-JA%E3%81%B5%E3%81%8B%E3%82%84_%E6%B7%B1%E8%B0%B7%E3%81%AD%E3%81%8E_%284100531049%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:JA%E3%81%B5%E3%81%8B%E3%82%84_%E6%B7%B1%E8%B0%B7%E3%81%AD%E3%81%8E_%284100531049%29.jpg", "caption": "箱に入った深谷ねぎ", "credit": "写真：Martin Abegglen／CC BY-SA 2.0（Wikimedia Commons）"},
        "内陸の自動車工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/16/HONDA_saitama_factory_-_panoramio.jpg/960px-HONDA_saitama_factory_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:HONDA_saitama_factory_-_panoramio.jpg", "caption": "埼玉県にある自動車工場", "credit": "写真：panoramio投稿者／CC BY-SA 3.0（Wikimedia Commons）"},
        "狭山茶": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2d/Iruma_Sayama_Tea_Field_1.JPG/960px-Iruma_Sayama_Tea_Field_1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Iruma_Sayama_Tea_Field_1.JPG", "caption": "入間市の狭山茶の茶畑", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "12": {
        "九十九里浜": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/67/Kujukuri_be%EF%B8%8F%EF%B8%8F%EF%B8%8Fach_6.jpg/960px-Kujukuri_be%EF%B8%8F%EF%B8%8F%EF%B8%8Fach_6.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kujukuri_be%EF%B8%8F%EF%B8%8F%EF%B8%8Fach_6.jpg", "caption": "九十九里浜の砂浜", "credit": "写真：Syced／CC0（Wikimedia Commons）"},
        "大山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/%E5%A4%A7%E5%B1%B1%E5%8D%83%E6%9E%9A%E7%94%B0_%E5%8D%83%E8%91%89%E7%9C%8C%E9%B4%A8%E5%B7%9D%E5%B8%82_%E7%94%B0%E6%A4%8D%E3%81%88%E7%9B%B4%E5%BE%8C_-_panoramio.jpg/960px-%E5%A4%A7%E5%B1%B1%E5%8D%83%E6%9E%9A%E7%94%B0_%E5%8D%83%E8%91%89%E7%9C%8C%E9%B4%A8%E5%B7%9D%E5%B8%82_%E7%94%B0%E6%A4%8D%E3%81%88%E7%9B%B4%E5%BE%8C_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%A4%A7%E5%B1%B1%E5%8D%83%E6%9E%9A%E7%94%B0_%E5%8D%83%E8%91%89%E7%9C%8C%E9%B4%A8%E5%B7%9D%E5%B8%82_%E7%94%B0%E6%A4%8D%E3%81%88%E7%9B%B4%E5%BE%8C_-_panoramio.jpg", "caption": "大山のふもとの大山千枚田（鴨川市）", "credit": "写真：Toshihiro Matsui／CC BY-SA 3.0（Wikimedia Commons）"},
        "落花生（ピーナッツ）": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e7/Bocchi_in_Tako_town%2C_Chiba.jpg/960px-Bocchi_in_Tako_town%2C_Chiba.jpg", "page": "https://commons.wikimedia.org/wiki/File:Bocchi_in_Tako_town%2C_Chiba.jpg", "caption": "畑で落花生をかわかす「ぼっち」（多古町）", "credit": "写真：On-chan／CC0（Wikimedia Commons）"},
        "京葉工業地域": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0b/Keiyo_Coastal_Industrial_Region_02.jpg/960px-Keiyo_Coastal_Industrial_Region_02.jpg", "page": "https://commons.wikimedia.org/wiki/File:Keiyo_Coastal_Industrial_Region_02.jpg", "caption": "京葉工業地域の工場と港", "credit": "写真：Σ64／CC BY 4.0（Wikimedia Commons）"},
        "銚子の漁業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0c/Choshi_Fishing_Port_02.jpg/960px-Choshi_Fishing_Port_02.jpg", "page": "https://commons.wikimedia.org/wiki/File:Choshi_Fishing_Port_02.jpg", "caption": "銚子漁港", "credit": "写真：Higa4／CC0（Wikimedia Commons）"},
    },
    "13": {
        "狭山丘陵": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7f/Sayama-from-rokudousan.JPG/960px-Sayama-from-rokudousan.JPG", "page": "https://commons.wikimedia.org/wiki/File:Sayama-from-rokudousan.JPG", "caption": "六道山公園から見た狭山丘陵", "credit": "写真：Nyao148／CC BY-SA 3.0（Wikimedia Commons）"},
        "多摩川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/26/Tama_River%2C_Japan%3B_August_2016_%2801%29.jpg/960px-Tama_River%2C_Japan%3B_August_2016_%2801%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tama_River%2C_Japan%3B_August_2016_%2801%29.jpg", "caption": "多摩川の上流", "credit": "写真：雷太／CC BY 2.0（Wikimedia Commons）"},
        "高尾山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7f/Mt.Takao_03.jpg/960px-Mt.Takao_03.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Takao_03.jpg", "caption": "城山から見た高尾山", "credit": "写真：Σ64／CC BY 3.0（Wikimedia Commons）"},
        "印刷・出版": {"src": "https://upload.wikimedia.org/wikipedia/commons/0/05/Toppan_Plinting_%28Koishikawa_Bldg.%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Toppan_Plinting_%28Koishikawa_Bldg.%29.jpg", "caption": "文京区にある印刷会社のビル", "credit": "写真：Lombroso／パブリックドメイン（Wikimedia Commons）"},
        "小松菜": {"src": "https://upload.wikimedia.org/wikipedia/commons/d/dd/Komatsuna.jpg", "page": "https://commons.wikimedia.org/wiki/File:Komatsuna.jpg", "caption": "小松菜", "credit": "写真：日陰猫Joga／CC BY-SA 3.0（Wikimedia Commons）"},
        "金融・商業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f7/Tokyo_Marunouchi01s3872.jpg/960px-Tokyo_Marunouchi01s3872.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tokyo_Marunouchi01s3872.jpg", "caption": "丸の内のビル街", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
    },
    "14": {
        "相模湾": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fd/SagamiBay.jpg/960px-SagamiBay.jpg", "page": "https://commons.wikimedia.org/wiki/File:SagamiBay.jpg", "caption": "鎌倉の近くから見た相模湾", "credit": "写真：P. Hughes／CC BY-SA 4.0（Wikimedia Commons）"},
        "相模川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0f/Sagamigawa.JPG/960px-Sagamigawa.JPG", "page": "https://commons.wikimedia.org/wiki/File:Sagamigawa.JPG", "caption": "高田橋から見た相模川", "credit": "写真：Σ64／CC BY-SA 3.0（Wikimedia Commons）"},
        "丹沢山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9c/Mt.Tanzawa_from_Mt.Hudounomine.JPG/960px-Mt.Tanzawa_from_Mt.Hudounomine.JPG", "page": "https://commons.wikimedia.org/wiki/File:Mt.Tanzawa_from_Mt.Hudounomine.JPG", "caption": "不動ノ峰から見た丹沢山", "credit": "写真：Σ64／CC BY-SA 3.0（Wikimedia Commons）"},
        "箱根山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/18/Hakone_Volcano_20121110.jpg/960px-Hakone_Volcano_20121110.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hakone_Volcano_20121110.jpg", "caption": "箱根山のカルデラの中の山々", "credit": "写真：Batholith／パブリックドメイン（Wikimedia Commons）"},
        "京浜工業地帯": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/41/Keihin-Industrial-Area.jpg/960px-Keihin-Industrial-Area.jpg", "page": "https://commons.wikimedia.org/wiki/File:Keihin-Industrial-Area.jpg", "caption": "京浜工業地帯の工場と海", "credit": "写真：MaedaAkihiko／CC0（Wikimedia Commons）"},
        "だいこん": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a9/Miura_daikon_01.jpg/960px-Miura_daikon_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Miura_daikon_01.jpg", "caption": "三浦市の直売所の三浦だいこん", "credit": "写真：KQuhen／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "15": {
        "越後平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/82/Echigo_plain_from_Mount_Yahiko_Niigata_JPN_001.jpg/960px-Echigo_plain_from_Mount_Yahiko_Niigata_JPN_001.jpg", "page": "https://commons.wikimedia.org/wiki/File:Echigo_plain_from_Mount_Yahiko_Niigata_JPN_001.jpg", "caption": "弥彦山から見た越後平野", "credit": "写真：Ignis／CC BY-SA 3.0（Wikimedia Commons）"},
        "信濃川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f7/%E4%BF%A1%E6%BF%83%E5%B7%9D%E3%81%AE%E4%B8%87%E4%BB%A3%E6%A9%8B20231209-P1035346.jpg/960px-%E4%BF%A1%E6%BF%83%E5%B7%9D%E3%81%AE%E4%B8%87%E4%BB%A3%E6%A9%8B20231209-P1035346.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E4%BF%A1%E6%BF%83%E5%B7%9D%E3%81%AE%E4%B8%87%E4%BB%A3%E6%A9%8B20231209-P1035346.jpg", "caption": "新潟市の萬代橋と信濃川", "credit": "写真：くろふね／CC BY 4.0（Wikimedia Commons）"},
        "阿賀野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/Agano_river_in_Aga_town.jpg/960px-Agano_river_in_Aga_town.jpg", "page": "https://commons.wikimedia.org/wiki/File:Agano_river_in_Aga_town.jpg", "caption": "阿賀町を流れる阿賀野川", "credit": "写真：Altomarina／CC BY-SA 3.0（Wikimedia Commons）"},
        "妙高山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0b/Mt_Myoko_-_panoramio.jpg/960px-Mt_Myoko_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt_Myoko_-_panoramio.jpg", "caption": "南南西から見た妙高山", "credit": "写真：jenterri／CC BY-SA 3.0（Wikimedia Commons）"},
        "越後平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/bf/Echigo_plain_paddy_fields.jpg/960px-Echigo_plain_paddy_fields.jpg", "page": "https://commons.wikimedia.org/wiki/File:Echigo_plain_paddy_fields.jpg", "caption": "新潟市北区の田んぼ", "credit": "写真：yamakidoms／CC BY-SA 2.0（Wikimedia Commons）"},
        "燕三条の金属加工": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/69/Masashi_Kokuen_Kiritsuke_Petty_135mm_%282026%29-104A7479.jpg/960px-Masashi_Kokuen_Kiritsuke_Petty_135mm_%282026%29-104A7479.jpg", "page": "https://commons.wikimedia.org/wiki/File:Masashi_Kokuen_Kiritsuke_Petty_135mm_%282026%29-104A7479.jpg", "caption": "三条市の職人がつくった包丁", "credit": "写真：Frank Schulenburg／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "16": {
        "砺波平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/f/f8/Aerial_photograph_of_Dispersed_settlement_in_Tonami_plain.jpg", "page": "https://commons.wikimedia.org/wiki/File:Aerial_photograph_of_Dispersed_settlement_in_Tonami_plain.jpg", "caption": "空から見た砺波平野の散居村", "credit": "写真：Tawashi2006／表示（Attribution）（Wikimedia Commons）"},
        "庄川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/28/%E5%BA%84%E5%B7%9D_Shogawa_River_-_panoramio.jpg/960px-%E5%BA%84%E5%B7%9D_Shogawa_River_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%BA%84%E5%B7%9D_Shogawa_River_-_panoramio.jpg", "caption": "庄川の流れ", "credit": "写真：lienyuan lee／CC BY 3.0（Wikimedia Commons）"},
        "黒部川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cf/%E9%BB%92%E9%83%A8%E5%B3%A1%E8%B0%B7%E9%89%84%E9%81%9320221103-IMG_4282.jpg/960px-%E9%BB%92%E9%83%A8%E5%B3%A1%E8%B0%B7%E9%89%84%E9%81%9320221103-IMG_4282.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E9%BB%92%E9%83%A8%E5%B3%A1%E8%B0%B7%E9%89%84%E9%81%9320221103-IMG_4282.jpg", "caption": "黒部峡谷を流れる黒部川", "credit": "写真：くろふね／CC BY 4.0（Wikimedia Commons）"},
        "立山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/df/%E9%9B%A8%E6%99%B4%E6%B5%B7%E5%B2%B8%EF%BC%88%E5%A5%B3%E5%B2%A9%E3%83%BB%E7%AB%8B%E5%B1%B1%E9%80%A3%E5%B3%B0%EF%BC%8920250215-IMG_2923.jpg/960px-%E9%9B%A8%E6%99%B4%E6%B5%B7%E5%B2%B8%EF%BC%88%E5%A5%B3%E5%B2%A9%E3%83%BB%E7%AB%8B%E5%B1%B1%E9%80%A3%E5%B3%B0%EF%BC%8920250215-IMG_2923.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E9%9B%A8%E6%99%B4%E6%B5%B7%E5%B2%B8%EF%BC%88%E5%A5%B3%E5%B2%A9%E3%83%BB%E7%AB%8B%E5%B1%B1%E9%80%A3%E5%B3%B0%EF%BC%8920250215-IMG_2923.jpg", "caption": "雨晴海岸から見た立山連峰", "credit": "写真：くろふね／CC BY 4.0（Wikimedia Commons）"},
        "砺波平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/020609%E7%B8%84%E3%81%8C%E6%B1%A0%E3%81%8B%E3%82%89%E6%95%A3%E5%B1%85%E6%9D%91%E3%82%92%E8%A6%8B%E4%B8%8B%E3%82%8D%E3%81%99_-_panoramio_%281%29.jpg/960px-020609%E7%B8%84%E3%81%8C%E6%B1%A0%E3%81%8B%E3%82%89%E6%95%A3%E5%B1%85%E6%9D%91%E3%82%92%E8%A6%8B%E4%B8%8B%E3%82%8D%E3%81%99_-_panoramio_%281%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:020609%E7%B8%84%E3%81%8C%E6%B1%A0%E3%81%8B%E3%82%89%E6%95%A3%E5%B1%85%E6%9D%91%E3%82%92%E8%A6%8B%E4%B8%8B%E3%82%8D%E3%81%99_-_panoramio_%281%29.jpg", "caption": "縄が池から見下ろした散居村と田んぼ", "credit": "写真：daizukan／CC BY 3.0（Wikimedia Commons）"},
        "医薬品工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/38/%E6%88%A6%E5%89%8D%E3%81%AE%E5%A3%B2%E8%96%AC%E5%95%86%E4%BA%BA.jpg/960px-%E6%88%A6%E5%89%8D%E3%81%AE%E5%A3%B2%E8%96%AC%E5%95%86%E4%BA%BA.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%88%A6%E5%89%8D%E3%81%AE%E5%A3%B2%E8%96%AC%E5%95%86%E4%BA%BA.jpg", "caption": "薬を背負って全国をまわった富山の売薬さん（戦前）", "credit": "写真：鉄道省／パブリックドメイン（Wikimedia Commons）"},
    },
    "17": {
        "河北潟": {"src": "https://upload.wikimedia.org/wikipedia/commons/c/cd/Kahokugata.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kahokugata.jpg", "caption": "河北潟", "credit": "写真：Akimoto／CC BY-SA 3.0（Wikimedia Commons）"},
        "手取川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/21/%E6%89%8B%E5%8F%96%E5%B7%9D_%E5%B7%9D%E5%8C%97%E5%A4%A7%E6%A9%8B%E3%82%88%E3%82%8A%E9%B6%B4%E6%9D%A5%E5%81%B4_-_panoramio.jpg/960px-%E6%89%8B%E5%8F%96%E5%B7%9D_%E5%B7%9D%E5%8C%97%E5%A4%A7%E6%A9%8B%E3%82%88%E3%82%8A%E9%B6%B4%E6%9D%A5%E5%81%B4_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%89%8B%E5%8F%96%E5%B7%9D_%E5%B7%9D%E5%8C%97%E5%A4%A7%E6%A9%8B%E3%82%88%E3%82%8A%E9%B6%B4%E6%9D%A5%E5%81%B4_-_panoramio.jpg", "caption": "川北大橋から見た手取川", "credit": "写真：クハ４１９－５／CC BY-SA 3.0（Wikimedia Commons）"},
        "白山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/48/Mount_Haku_in_May_from_Komatsu%2C_Ishikawa_prefecture.jpg/960px-Mount_Haku_in_May_from_Komatsu%2C_Ishikawa_prefecture.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Haku_in_May_from_Komatsu%2C_Ishikawa_prefecture.jpg", "caption": "小松市から見た白山", "credit": "写真：Pelagius69／CC BY-SA 3.0（Wikimedia Commons）"},
        "金沢箔": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/da/Kanazawa_Gold_Factory.jpg/960px-Kanazawa_Gold_Factory.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kanazawa_Gold_Factory.jpg", "caption": "金沢の工房での金箔づくり", "credit": "写真：Eckhard Pecher／CC BY 2.5（Wikimedia Commons）"},
        "加賀平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/20090621%E9%87%91%E6%B2%A2%E5%B9%B3%E9%87%8E%E7%99%BD%E5%B1%B1%E5%B8%82%E5%91%A8%E8%BE%BA.jpg/960px-20090621%E9%87%91%E6%B2%A2%E5%B9%B3%E9%87%8E%E7%99%BD%E5%B1%B1%E5%B8%82%E5%91%A8%E8%BE%BA.jpg", "page": "https://commons.wikimedia.org/wiki/File:20090621%E9%87%91%E6%B2%A2%E5%B9%B3%E9%87%8E%E7%99%BD%E5%B1%B1%E5%B8%82%E5%91%A8%E8%BE%BA.jpg", "caption": "空から見た白山市あたりの平野", "credit": "写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "18": {
        "越前海岸": {"src": "https://upload.wikimedia.org/wikipedia/commons/b/b6/Etizenkaigan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Etizenkaigan.jpg", "caption": "越前海岸", "credit": "写真：Akimoto／CC BY-SA 3.0（Wikimedia Commons）"},
        "九頭竜川": {"src": "https://upload.wikimedia.org/wikipedia/commons/9/95/Kuzuryu-river_Matsuoka.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kuzuryu-river_Matsuoka.jpg", "caption": "永平寺町（旧松岡町）の九頭竜川", "credit": "写真：Bakkai／CC BY-SA 3.0（Wikimedia Commons）"},
        "めがね枠": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e5/Megane_museum_sabae.jpg/960px-Megane_museum_sabae.jpg", "page": "https://commons.wikimedia.org/wiki/File:Megane_museum_sabae.jpg", "caption": "鯖江市のめがねミュージアム", "credit": "写真：Opqr／CC BY-SA 4.0（Wikimedia Commons）"},
        "越前がに": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/16/Chionoecetes_opilio_EchizenMatsushima.jpg/960px-Chionoecetes_opilio_EchizenMatsushima.jpg", "page": "https://commons.wikimedia.org/wiki/File:Chionoecetes_opilio_EchizenMatsushima.jpg", "caption": "越前松島水族館のズワイガニ（越前がに）", "credit": "写真：Totti／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "19": {
        "甲府盆地": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/14/From_Fruit_park_the_view_of_Kofu_basin_and_Mt._Fuji.jpg/960px-From_Fruit_park_the_view_of_Kofu_basin_and_Mt._Fuji.jpg", "page": "https://commons.wikimedia.org/wiki/File:From_Fruit_park_the_view_of_Kofu_basin_and_Mt._Fuji.jpg", "caption": "笛吹川フルーツ公園から見た甲府盆地と富士山", "credit": "写真：Sakaori／CC BY-SA 3.0（Wikimedia Commons）"},
        "富士川": {"src": "https://upload.wikimedia.org/wikipedia/commons/2/20/Fuji-fujigawa.jpg", "page": "https://commons.wikimedia.org/wiki/File:Fuji-fujigawa.jpg", "caption": "富士川と富士山", "credit": "写真：Ans／CC BY-SA 3.0（Wikimedia Commons）"},
        "富士山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/65/%E6%B2%B3%E5%8F%A3%E6%B9%96%E3%81%8B%E3%82%89%E3%81%AE%E5%AF%8C%E5%A3%AB%E5%B1%B1.jpg/960px-%E6%B2%B3%E5%8F%A3%E6%B9%96%E3%81%8B%E3%82%89%E3%81%AE%E5%AF%8C%E5%A3%AB%E5%B1%B1.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%B2%B3%E5%8F%A3%E6%B9%96%E3%81%8B%E3%82%89%E3%81%AE%E5%AF%8C%E5%A3%AB%E5%B1%B1.jpg", "caption": "河口湖から見た富士山", "credit": "写真：くろふね／CC BY-SA 4.0（Wikimedia Commons）"},
        "赤岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d0/Aka-dake_%288222656061%29.jpg/960px-Aka-dake_%288222656061%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Aka-dake_%288222656061%29.jpg", "caption": "北から見た赤岳", "credit": "写真：keiichiro shikano／CC BY 2.0（Wikimedia Commons）"},
        "ぶどう": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ad/Katsunuma_vineyard_02.jpg/960px-Katsunuma_vineyard_02.jpg", "page": "https://commons.wikimedia.org/wiki/File:Katsunuma_vineyard_02.jpg", "caption": "勝沼のぶどう畑", "credit": "写真：genta_hgr／CC BY 2.0（Wikimedia Commons）"},
        "桃": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/55/Kofu_Basin_Peach_blossom_and_the_Minami_Alps.JPG/960px-Kofu_Basin_Peach_blossom_and_the_Minami_Alps.JPG", "page": "https://commons.wikimedia.org/wiki/File:Kofu_Basin_Peach_blossom_and_the_Minami_Alps.JPG", "caption": "甲府盆地の桃の花と南アルプス", "credit": "写真：Sakaori／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "20": {
        "千曲川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3a/Chikuma_River_Yashima_Bridge_Nagano.jpg/960px-Chikuma_River_Yashima_Bridge_Nagano.jpg", "page": "https://commons.wikimedia.org/wiki/File:Chikuma_River_Yashima_Bridge_Nagano.jpg", "caption": "長野市の屋島橋から見た千曲川", "credit": "写真：Naganojmmmm／CC BY-SA 4.0（Wikimedia Commons）"},
        "槍ヶ岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2c/05_Yarigatake_from_Higashikamaone_2000-8-16.jpg/960px-05_Yarigatake_from_Higashikamaone_2000-8-16.jpg", "page": "https://commons.wikimedia.org/wiki/File:05_Yarigatake_from_Higashikamaone_2000-8-16.jpg", "caption": "東鎌尾根から見た槍ヶ岳", "credit": "写真：Alpsdake／パブリックドメイン（Wikimedia Commons）"},
        "レタス": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3b/Nobeyama-Lettuce.JPG/960px-Nobeyama-Lettuce.JPG", "page": "https://commons.wikimedia.org/wiki/File:Nobeyama-Lettuce.JPG", "caption": "野辺山のレタス畑（川上村のとなり）", "credit": "写真：Miyuki Meinaka／パブリックドメイン（Wikimedia Commons）"},
        "精密機械工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/10/Lake_Suwa_as_seen_from_Tateishi_Park_%28east%29.jpg/960px-Lake_Suwa_as_seen_from_Tateishi_Park_%28east%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Lake_Suwa_as_seen_from_Tateishi_Park_%28east%29.jpg", "caption": "立石公園から見た諏訪湖とまわりの町", "credit": "写真：Irvin／CC BY 4.0（Wikimedia Commons）"},
    },
    "21": {
        "長良川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e5/Nagara_River_and_Mount_Kinka.jpg/960px-Nagara_River_and_Mount_Kinka.jpg", "page": "https://commons.wikimedia.org/wiki/File:Nagara_River_and_Mount_Kinka.jpg", "caption": "岐阜市の長良川と金華山", "credit": "写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）"},
        "木曽川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e2/Kiso_River_from_Sarubami_Castle_2010-11-23.jpg/960px-Kiso_River_from_Sarubami_Castle_2010-11-23.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kiso_River_from_Sarubami_Castle_2010-11-23.jpg", "caption": "猿啄城跡から見た木曽川", "credit": "写真：Alpsdake／CC0（Wikimedia Commons）"},
        "乗鞍岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b4/Norikuradake_from_Kisokomagatake_7th_2007-4-29.JPG/960px-Norikuradake_from_Kisokomagatake_7th_2007-4-29.JPG", "page": "https://commons.wikimedia.org/wiki/File:Norikuradake_from_Kisokomagatake_7th_2007-4-29.JPG", "caption": "木曽駒ヶ岳から見た乗鞍岳", "credit": "写真：Alpsdake／パブリックドメイン（Wikimedia Commons）"},
        "白山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e4/Mount_Haku_from_Mount_Anbo.jpg/960px-Mount_Haku_from_Mount_Anbo.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Haku_from_Mount_Anbo.jpg", "caption": "飛騨市の安峰山から見た白山", "credit": "写真：Alpsdake／CC0（Wikimedia Commons）"},
        "美濃焼": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/09/Shallow_bowl_with_pine_tree_design%2C_Mino_ware%2C_Shino_type%2C_Azuchi-Momoyama_to_Edo_period%2C_1500s-1600s_AD%2C_ceramic_-_Tokyo_National_Museum_-_Tokyo%2C_Japan_-_DSC09480.jpg/960px-Shallow_bowl_with_pine_tree_design%2C_Mino_ware%2C_Shino_type%2C_Azuchi-Momoyama_to_Edo_period%2C_1500s-1600s_AD%2C_ceramic_-_Tokyo_National_Museum_-_Tokyo%2C_Japan_-_DSC09480.jpg", "page": "https://commons.wikimedia.org/wiki/File:Shallow_bowl_with_pine_tree_design%2C_Mino_ware%2C_Shino_type%2C_Azuchi-Momoyama_to_Edo_period%2C_1500s-1600s_AD%2C_ceramic_-_Tokyo_National_Museum_-_Tokyo%2C_Japan_-_DSC09480.jpg", "caption": "美濃焼（志野）の皿（東京国立博物館）", "credit": "写真：Daderot／パブリックドメイン（Wikimedia Commons）"},
        "飛騨の木工": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3c/Hida_Crafts_Museum_ac_%281%29.jpg/960px-Hida_Crafts_Museum_ac_%281%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hida_Crafts_Museum_ac_%281%29.jpg", "caption": "飛騨の木工の技を伝える「飛騨の匠文化館」（飛騨市）", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "22": {
        "牧之原台地": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/82/Tea_Plantation.jpg/960px-Tea_Plantation.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tea_Plantation.jpg", "caption": "牧之原台地の茶畑", "credit": "写真：久保嶋宏明／CC BY-SA 3.0（Wikimedia Commons）"},
        "大井川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/Shimada_20220708115025_%2852278777974%29.jpg/960px-Shimada_20220708115025_%2852278777974%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Shimada_20220708115025_%2852278777974%29.jpg", "caption": "島田市を流れる大井川", "credit": "写真：inunami／CC BY 2.0（Wikimedia Commons）"},
        "天竜川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/76/Tenry%C5%AB_River%2C_Tenry%C5%AB_Ward_Hamamatsu_2012.JPG/960px-Tenry%C5%AB_River%2C_Tenry%C5%AB_Ward_Hamamatsu_2012.JPG", "page": "https://commons.wikimedia.org/wiki/File:Tenry%C5%AB_River%2C_Tenry%C5%AB_Ward_Hamamatsu_2012.JPG", "caption": "浜松市天竜区の天竜川", "credit": "写真：Tomio344456／CC BY-SA 3.0（Wikimedia Commons）"},
        "富士山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/00/Tanuki_ko_no_Fuji_san_20181130.jpg/960px-Tanuki_ko_no_Fuji_san_20181130.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tanuki_ko_no_Fuji_san_20181130.jpg", "caption": "田貫湖（富士宮市）から見た富士山", "credit": "写真：AnthonyKwok／CC BY 4.0（Wikimedia Commons）"},
        "間ノ岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2e/%E8%A5%BF%E8%BE%B2%E9%B3%A5%E5%B2%B3%E3%81%AE%E7%99%BB%E3%82%8A%E3%81%8B%E3%82%89%E9%96%93%E3%83%8E%E5%B2%B3%E3%82%92%E6%9C%9B%E3%82%80.jpg/960px-%E8%A5%BF%E8%BE%B2%E9%B3%A5%E5%B2%B3%E3%81%AE%E7%99%BB%E3%82%8A%E3%81%8B%E3%82%89%E9%96%93%E3%83%8E%E5%B2%B3%E3%82%92%E6%9C%9B%E3%82%80.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E8%A5%BF%E8%BE%B2%E9%B3%A5%E5%B2%B3%E3%81%AE%E7%99%BB%E3%82%8A%E3%81%8B%E3%82%89%E9%96%93%E3%83%8E%E5%B2%B3%E3%82%92%E6%9C%9B%E3%82%80.jpg", "caption": "西農鳥岳から見た間ノ岳", "credit": "写真：Koda6029／CC BY-SA 4.0（Wikimedia Commons）"},
        "茶": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4c/Omaezaki_green_tea_fields.JPG/960px-Omaezaki_green_tea_fields.JPG", "page": "https://commons.wikimedia.org/wiki/File:Omaezaki_green_tea_fields.JPG", "caption": "御前崎市の茶畑", "credit": "写真：Barryvalder／CC BY-SA 3.0（Wikimedia Commons）"},
        "楽器・オートバイ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8f/Hamamatsu_Museum_of_Musical_Instruments_Historical_Pianos.jpg/960px-Hamamatsu_Museum_of_Musical_Instruments_Historical_Pianos.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hamamatsu_Museum_of_Musical_Instruments_Historical_Pianos.jpg", "caption": "浜松市楽器博物館のピアノ", "credit": "写真：ScribblingGeek／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "23": {
        "渥美半島": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/07/Atsumi_Peninsula_from_Mount_Amagoi.jpg/960px-Atsumi_Peninsula_from_Mount_Amagoi.jpg", "page": "https://commons.wikimedia.org/wiki/File:Atsumi_Peninsula_from_Mount_Amagoi.jpg", "caption": "雨乞山から見た渥美半島（田原市）", "credit": "写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）"},
        "矢作川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/ce/Yahagi_River%2C_Shirahama-cho_Toyota_2011.JPG/960px-Yahagi_River%2C_Shirahama-cho_Toyota_2011.JPG", "page": "https://commons.wikimedia.org/wiki/File:Yahagi_River%2C_Shirahama-cho_Toyota_2011.JPG", "caption": "豊田大橋から見た矢作川", "credit": "写真：Tomio344456／CC BY-SA 3.0（Wikimedia Commons）"},
        "茶臼山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/94/Mount_Chausu_and_Yahazu_Pond.jpg/960px-Mount_Chausu_and_Yahazu_Pond.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Chausu_and_Yahazu_Pond.jpg", "caption": "茶臼山と矢筈池", "credit": "写真：kazu2011／CC BY-SA 3.0（Wikimedia Commons）"},
        "中京の自動車工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/36/TOYOTA_MOTOR_HOMSHA_PLANT_JD19j13a.jpg/960px-TOYOTA_MOTOR_HOMSHA_PLANT_JD19j13a.jpg", "page": "https://commons.wikimedia.org/wiki/File:TOYOTA_MOTOR_HOMSHA_PLANT_JD19j13a.jpg", "caption": "豊田市にある自動車工場", "credit": "写真：Oka21000／CC BY-SA 4.0（Wikimedia Commons）"},
        "瀬戸焼": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Kamagaki_no_Komichi_ac_%284%29.jpg/960px-Kamagaki_no_Komichi_ac_%284%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kamagaki_no_Komichi_ac_%284%29.jpg", "caption": "瀬戸市の「窯垣の小径」にある登り窯", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "24": {
        "英虞湾": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a1/Ago_Bay_before_sunrise.JPG/960px-Ago_Bay_before_sunrise.JPG", "page": "https://commons.wikimedia.org/wiki/File:Ago_Bay_before_sunrise.JPG", "caption": "日の出前の英虞湾（志摩市）", "credit": "写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）"},
        "宮川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/Cherry_blossoms_at_Miyagawa-Tsutsumi01.jpg/960px-Cherry_blossoms_at_Miyagawa-Tsutsumi01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Cherry_blossoms_at_Miyagawa-Tsutsumi01.jpg", "caption": "伊勢市の宮川堤の桜", "credit": "写真：Tawashi2006／CC BY 2.1 jp（Wikimedia Commons）"},
        "御在所山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0c/Mount_Gozaisho_from_Mount_Kirara.jpg/960px-Mount_Gozaisho_from_Mount_Kirara.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Gozaisho_from_Mount_Kirara.jpg", "caption": "釈迦ヶ岳の雲母峰から見た御在所山", "credit": "写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）"},
        "真珠養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8d/Pearl_Cultivation_in_Tategami_2016.jpg/960px-Pearl_Cultivation_in_Tategami_2016.jpg", "page": "https://commons.wikimedia.org/wiki/File:Pearl_Cultivation_in_Tategami_2016.jpg", "caption": "英虞湾（志摩市立神）の真珠いかだ", "credit": "写真：Miyuki Meinaka／CC BY-SA 4.0（Wikimedia Commons）"},
        "石油化学コンビナート": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/Gasometer_in_Yokkaichi_Kombinat_01.jpg/960px-Gasometer_in_Yokkaichi_Kombinat_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Gasometer_in_Yokkaichi_Kombinat_01.jpg", "caption": "四日市コンビナートのガスタンク", "credit": "写真：Ken OHYAMA／CC BY-SA 2.0（Wikimedia Commons）"},
    },
    "25": {
        "琵琶湖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/47/LakeBiwa_20190505_085953.jpg/960px-LakeBiwa_20190505_085953.jpg", "page": "https://commons.wikimedia.org/wiki/File:LakeBiwa_20190505_085953.jpg", "caption": "琵琶湖と竹生島", "credit": "写真：Ka23 13／CC BY-SA 4.0（Wikimedia Commons）"},
        "伊吹山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b1/Mount_Ibuki_%28from_Kohoku_mizudori_station%29.JPG/960px-Mount_Ibuki_%28from_Kohoku_mizudori_station%29.JPG", "page": "https://commons.wikimedia.org/wiki/File:Mount_Ibuki_%28from_Kohoku_mizudori_station%29.JPG", "caption": "長浜市の湖北みずどりステーションから見た伊吹山", "credit": "写真：Alpsdake／CC BY-SA 3.0（Wikimedia Commons）"},
        "比叡山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cc/Drone_panorama_of_Mount_Hiei_from_the_southwest.jpg/960px-Drone_panorama_of_Mount_Hiei_from_the_southwest.jpg", "page": "https://commons.wikimedia.org/wiki/File:Drone_panorama_of_Mount_Hiei_from_the_southwest.jpg", "caption": "南西の空から見た比叡山", "credit": "写真：Benlisquare／CC BY-SA 4.0（Wikimedia Commons）"},
        "近江米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d8/%E6%BB%8B%E8%B3%80%E7%9C%8C%E6%9D%B1%E8%BF%91%E6%B1%9F%E5%B8%82%E5%BB%BA%E9%83%A8%E5%8D%97%E7%94%BA_-_panoramio.jpg/960px-%E6%BB%8B%E8%B3%80%E7%9C%8C%E6%9D%B1%E8%BF%91%E6%B1%9F%E5%B8%82%E5%BB%BA%E9%83%A8%E5%8D%97%E7%94%BA_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%BB%8B%E8%B3%80%E7%9C%8C%E6%9D%B1%E8%BF%91%E6%B1%9F%E5%B8%82%E5%BB%BA%E9%83%A8%E5%8D%97%E7%94%BA_-_panoramio.jpg", "caption": "東近江市の田んぼ", "credit": "写真：gundam2345／CC BY 3.0（Wikimedia Commons）"},
        "琵琶湖の漁業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e2/SG6-5200_%2821040614372%29.jpg/960px-SG6-5200_%2821040614372%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:SG6-5200_%2821040614372%29.jpg", "caption": "琵琶湖の八坂港にとまる船", "credit": "写真：先従隗始／CC0（Wikimedia Commons）"},
        "ふなずし": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a9/Funazushi.jpg/960px-Funazushi.jpg", "page": "https://commons.wikimedia.org/wiki/File:Funazushi.jpg", "caption": "ふなずし", "credit": "写真：Kida Yasuo／CC BY 2.0（Wikimedia Commons）"},
    },
    "26": {
        "宇治川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/96/IMG_ujibasi.jpg/960px-IMG_ujibasi.jpg", "page": "https://commons.wikimedia.org/wiki/File:IMG_ujibasi.jpg", "caption": "宇治橋と宇治川", "credit": "写真：御影守駒氏／CC BY-SA 4.0（Wikimedia Commons）"},
        "宇治茶": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6e/Tea_Minami-yamashiro%2C_Kyoto_01.jpg/960px-Tea_Minami-yamashiro%2C_Kyoto_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tea_Minami-yamashiro%2C_Kyoto_01.jpg", "caption": "南山城村の茶畑", "credit": "写真：vera46／CC BY 2.0（Wikimedia Commons）"},
        "西陣織": {"src": "https://upload.wikimedia.org/wikipedia/commons/2/22/Fukuro_obi.JPG", "page": "https://commons.wikimedia.org/wiki/File:Fukuro_obi.JPG", "caption": "西陣織の帯（袋帯）", "credit": "写真：Ichiro Wada／CC BY-SA 3.0 cz（Wikimedia Commons）"},
    },
    "27": {
        "大阪平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/43/Ky%C5%AB-Yodo_River%2C_Osaka_14-Aug-2019.jpg/960px-Ky%C5%AB-Yodo_River%2C_Osaka_14-Aug-2019.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ky%C5%AB-Yodo_River%2C_Osaka_14-Aug-2019.jpg", "caption": "伊丹空港へ向かう飛行機から見た大阪平野と旧淀川", "credit": "写真：皓月旗／CC BY-SA 4.0（Wikimedia Commons）"},
        "淀川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/97/August_2007%2C_Yodo_River_seen_from_Umeda_Sky_Building_5.jpg/960px-August_2007%2C_Yodo_River_seen_from_Umeda_Sky_Building_5.jpg", "page": "https://commons.wikimedia.org/wiki/File:August_2007%2C_Yodo_River_seen_from_Umeda_Sky_Building_5.jpg", "caption": "梅田スカイビルから見た淀川", "credit": "写真：Syced／CC0（Wikimedia Commons）"},
        "阪神工業地帯": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/ba/Sakai-Senboku_Coastal_Industrial_Zone.jpg/960px-Sakai-Senboku_Coastal_Industrial_Zone.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sakai-Senboku_Coastal_Industrial_Zone.jpg", "caption": "堺泉北臨海工業地帯", "credit": "写真：Sakai Yayoi／CC0（Wikimedia Commons）"},
        "町工場の部品づくり": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e3/Direct_Connection_Lathe_%2821032514471%29.jpg/960px-Direct_Connection_Lathe_%2821032514471%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Direct_Connection_Lathe_%2821032514471%29.jpg", "caption": "金属をけずって部品をつくる旋盤（1938年製）", "credit": "写真：先従隗始／CC0（Wikimedia Commons）"},
    },
    "28": {
        "淡路島": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/79/Awajishima_Island_from_Bridge_World_Akashi.jpg/960px-Awajishima_Island_from_Bridge_World_Akashi.jpg", "page": "https://commons.wikimedia.org/wiki/File:Awajishima_Island_from_Bridge_World_Akashi.jpg", "caption": "明石海峡大橋の上から見た淡路島", "credit": "写真：Manish Prabhune／CC BY 4.0（Wikimedia Commons）"},
        "六甲山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/Rokkosaikoho01.JPG/960px-Rokkosaikoho01.JPG", "page": "https://commons.wikimedia.org/wiki/File:Rokkosaikoho01.JPG", "caption": "六甲山のいちばん高いところ", "credit": "写真：Mass Ave 975／CC BY-SA 3.0（Wikimedia Commons）"},
        "造船業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b2/Kobe_Mitsubishi_Heavy_Industries01s3200.jpg/960px-Kobe_Mitsubishi_Heavy_Industries01s3200.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kobe_Mitsubishi_Heavy_Industries01s3200.jpg", "caption": "神戸の造船所", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
        "たまねぎ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/74/Onion_shed_Enami_Nishigawa_ac_%282%29.jpg/960px-Onion_shed_Enami_Nishigawa_ac_%282%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Onion_shed_Enami_Nishigawa_ac_%282%29.jpg", "caption": "南あわじ市のたまねぎ小屋", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "29": {
        "吉野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a1/%E5%90%89%E9%87%8E%E5%B7%9D_%E5%A4%A7%E6%B7%80%E7%94%BA%E4%B8%8B%E6%B8%95%E3%81%AB%E3%81%A6_Yoshinogawa_2011.4.28_-_panoramio.jpg/960px-%E5%90%89%E9%87%8E%E5%B7%9D_%E5%A4%A7%E6%B7%80%E7%94%BA%E4%B8%8B%E6%B8%95%E3%81%AB%E3%81%A6_Yoshinogawa_2011.4.28_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%90%89%E9%87%8E%E5%B7%9D_%E5%A4%A7%E6%B7%80%E7%94%BA%E4%B8%8B%E6%B8%95%E3%81%AB%E3%81%A6_Yoshinogawa_2011.4.28_-_panoramio.jpg", "caption": "大淀町を流れる吉野川", "credit": "写真：Nankou Oronain／CC BY-SA 3.0（Wikimedia Commons）"},
        "大和川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/02/Yamato_River_in_Kashiwara%2C_Osaka001.JPG/960px-Yamato_River_in_Kashiwara%2C_Osaka001.JPG", "page": "https://commons.wikimedia.org/wiki/File:Yamato_River_in_Kashiwara%2C_Osaka001.JPG", "caption": "大阪府柏原市の大和川（奈良県から流れてきたところ）", "credit": "写真：Kansai explorer／CC BY 3.0（Wikimedia Commons）"},
        "熊野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fd/Kumano_River_Shingu_Wakayama01s2s4592.jpg/960px-Kumano_River_Shingu_Wakayama01s2s4592.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kumano_River_Shingu_Wakayama01s2s4592.jpg", "caption": "新宮市の熊野川（上流は奈良県の十津川）", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
        "大台ヶ原山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1c/Mount_Odaigahara_from_Mount_Hiwa.jpg/960px-Mount_Odaigahara_from_Mount_Hiwa.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Odaigahara_from_Mount_Hiwa.jpg", "caption": "檜塚から見た大台ヶ原山", "credit": "写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）"},
        "吉野の林業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cb/Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg/960px-Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sugi_plantation_along_the_Yoneshiro_River%2C_Akita_Pref%2C_Japan.jpg", "caption": "植林された杉の林（写真は秋田県）", "credit": "写真：掬茶／CC BY-SA 4.0（Wikimedia Commons）"},
        "柿": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6a/%E6%9F%BF%E7%95%91_Grove_of_persimmon_trees_2011.7.29_-_panoramio.jpg/960px-%E6%9F%BF%E7%95%91_Grove_of_persimmon_trees_2011.7.29_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%9F%BF%E7%95%91_Grove_of_persimmon_trees_2011.7.29_-_panoramio.jpg", "caption": "柿畑", "credit": "写真：Nankou Oronain／CC BY-SA 3.0（Wikimedia Commons）"},
        "なし": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/72/%E7%9F%B3%E5%B2%A1%E3%81%AE%E6%A2%A8%E7%95%91_-_panoramio.jpg/960px-%E7%9F%B3%E5%B2%A1%E3%81%AE%E6%A2%A8%E7%95%91_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E7%9F%B3%E5%B2%A1%E3%81%AE%E6%A2%A8%E7%95%91_-_panoramio.jpg", "caption": "なしの畑（写真は茨城県石岡市）", "credit": "写真：Toshihiro Matsui／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "30": {
        "有田川": {"src": "https://upload.wikimedia.org/wikipedia/commons/0/07/Minoshima_river_in_Arida.jpg", "page": "https://commons.wikimedia.org/wiki/File:Minoshima_river_in_Arida.jpg", "caption": "有田市を流れる有田川の河口ふきん", "credit": "写真：Bakkai／CC BY-SA 3.0（Wikimedia Commons）"},
        "紀の川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d2/Kinokawa_Wakayama.jpg/960px-Kinokawa_Wakayama.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kinokawa_Wakayama.jpg", "caption": "和歌山市の紀の川", "credit": "写真：Takato Marui／CC BY-SA 2.0（Wikimedia Commons）"},
        "みかん": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/99/Wakayama-Mount_Arida_mandarin_orange-xl.jpg/960px-Wakayama-Mount_Arida_mandarin_orange-xl.jpg", "page": "https://commons.wikimedia.org/wiki/File:Wakayama-Mount_Arida_mandarin_orange-xl.jpg", "caption": "有田市の「有田みかん」の山", "credit": "写真：有田市／CC BY 4.0（Wikimedia Commons）"},
        "梅": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/ca/Minabe-Bairin_Minabe_Wakayama03n4272.jpg/960px-Minabe-Bairin_Minabe_Wakayama03n4272.jpg", "page": "https://commons.wikimedia.org/wiki/File:Minabe-Bairin_Minabe_Wakayama03n4272.jpg", "caption": "みなべ町の南部梅林", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
    },
    "31": {
        "鳥取砂丘": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e1/Tottori-Sakyu_Tottori_Japan.JPG/960px-Tottori-Sakyu_Tottori_Japan.JPG", "page": "https://commons.wikimedia.org/wiki/File:Tottori-Sakyu_Tottori_Japan.JPG", "caption": "鳥取砂丘", "credit": "写真：Hashi photo／CC BY-SA 3.0（Wikimedia Commons）"},
        "千代川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/44/Sendai_River_Chizu_ac.jpg/960px-Sendai_River_Chizu_ac.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sendai_River_Chizu_ac.jpg", "caption": "智頭町を流れる千代川", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
        "大山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/Daisen_01.jpg/960px-Daisen_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Daisen_01.jpg", "caption": "西南西から見た大山", "credit": "写真：kobeoyaji／CC BY 2.1 jp（Wikimedia Commons）"},
        "なし": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a8/%E6%A2%A8%E7%95%91%40%E5%8D%83%E4%BB%A3%E7%94%B0_-_panoramio.jpg/960px-%E6%A2%A8%E7%95%91%40%E5%8D%83%E4%BB%A3%E7%94%B0_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%A2%A8%E7%95%91%40%E5%8D%83%E4%BB%A3%E7%94%B0_-_panoramio.jpg", "caption": "なしの畑（写真は茨城県）", "credit": "写真：Toshihiro Matsui／CC BY-SA 3.0（Wikimedia Commons）"},
        "らっきょう": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/74/Tottori_sand_dune_rakkyo2016.jpg/960px-Tottori_sand_dune_rakkyo2016.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tottori_sand_dune_rakkyo2016.jpg", "caption": "鳥取砂丘のらっきょう畑", "credit": "写真：㭍月例祭／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "32": {
        "宍道湖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ed/Lake_Shinji%2C_Matsue.jpg/960px-Lake_Shinji%2C_Matsue.jpg", "page": "https://commons.wikimedia.org/wiki/File:Lake_Shinji%2C_Matsue.jpg", "caption": "宍道湖の嫁ヶ島", "credit": "写真：Bernard Gagnon／CC BY-SA 3.0（Wikimedia Commons）"},
        "斐伊川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/93/Hii_river_Shimane_-_2023_Aug_20_various.jpeg/960px-Hii_river_Shimane_-_2023_Aug_20_various.jpeg", "page": "https://commons.wikimedia.org/wiki/File:Hii_river_Shimane_-_2023_Aug_20_various.jpeg", "caption": "斐伊川", "credit": "写真：Nesnad／CC BY 4.0（Wikimedia Commons）"},
        "三瓶山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f2/Mount_Sanbe_seen_from_the_west_.jpg/960px-Mount_Sanbe_seen_from_the_west_.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Sanbe_seen_from_the_west_.jpg", "caption": "西から見た三瓶山", "credit": "写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）"},
        "ヤマトシジミ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Shizimi%28corbicula_japonica%29_2014.jpg/960px-Shizimi%28corbicula_japonica%29_2014.jpg", "page": "https://commons.wikimedia.org/wiki/File:Shizimi%28corbicula_japonica%29_2014.jpg", "caption": "ヤマトシジミ", "credit": "写真：Kentin／CC BY-SA 4.0（Wikimedia Commons）"},
        "出雲平野の米": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4b/%E7%AF%89%E5%9C%B0%E6%9D%BE_%E5%B3%B6%E6%A0%B9%E7%9C%8C%E5%87%BA%E9%9B%B2%E5%B8%82_Nov_3%2C_2025.jpg/960px-%E7%AF%89%E5%9C%B0%E6%9D%BE_%E5%B3%B6%E6%A0%B9%E7%9C%8C%E5%87%BA%E9%9B%B2%E5%B8%82_Nov_3%2C_2025.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E7%AF%89%E5%9C%B0%E6%9D%BE_%E5%B3%B6%E6%A0%B9%E7%9C%8C%E5%87%BA%E9%9B%B2%E5%B8%82_Nov_3%2C_2025.jpg", "caption": "出雲平野の田んぼと「築地松」（家を風から守る松）", "credit": "写真：Spiegel／CC BY 4.0（Wikimedia Commons）"},
    },
    "33": {
        "岡山平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fa/Okayama_Plain_view.JPG/960px-Okayama_Plain_view.JPG", "page": "https://commons.wikimedia.org/wiki/File:Okayama_Plain_view.JPG", "caption": "岡山平野と児島湾", "credit": "写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）"},
        "旭川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d0/Asahi_River_Okayama_pref01bs3872.jpg/960px-Asahi_River_Okayama_pref01bs3872.jpg", "page": "https://commons.wikimedia.org/wiki/File:Asahi_River_Okayama_pref01bs3872.jpg", "caption": "岡山市を流れる旭川と岡山城", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
        "吉井川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/dc/Yoshii_River_Estuary.JPG/960px-Yoshii_River_Estuary.JPG", "page": "https://commons.wikimedia.org/wiki/File:Yoshii_River_Estuary.JPG", "caption": "吉井川の河口", "credit": "写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）"},
        "水島の臨海工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/dc/%E6%9D%B1%E3%81%8B%E3%82%89%E6%B0%B4%E5%B3%B6%E8%87%A8%E6%B5%B7%E5%B7%A5%E6%A5%AD%E5%9C%B0%E5%B8%AF%E3%82%92%E8%87%A8%E3%82%80.jpg/960px-%E6%9D%B1%E3%81%8B%E3%82%89%E6%B0%B4%E5%B3%B6%E8%87%A8%E6%B5%B7%E5%B7%A5%E6%A5%AD%E5%9C%B0%E5%B8%AF%E3%82%92%E8%87%A8%E3%82%80.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E6%9D%B1%E3%81%8B%E3%82%89%E6%B0%B4%E5%B3%B6%E8%87%A8%E6%B5%B7%E5%B7%A5%E6%A5%AD%E5%9C%B0%E5%B8%AF%E3%82%92%E8%87%A8%E3%82%80.jpg", "caption": "東から見た水島臨海工業地帯（倉敷市）", "credit": "写真：Tatushin／CC BY-SA 4.0（Wikimedia Commons）"},
        "白桃": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a5/Peach_fruit_3.jpg/960px-Peach_fruit_3.jpg", "page": "https://commons.wikimedia.org/wiki/File:Peach_fruit_3.jpg", "caption": "桃の実（写真は岡山県のものではありません）", "credit": "写真：Prianxi／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "34": {
        "広島湾": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/68/Hiroshima_Bay_%2814097127223%29.jpg/960px-Hiroshima_Bay_%2814097127223%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hiroshima_Bay_%2814097127223%29.jpg", "caption": "宮島の弥山から見た広島湾", "credit": "写真：redlegsfan21／CC BY-SA 2.0（Wikimedia Commons）"},
        "太田川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3a/Meiji_Bridge%2C_Hiroshima.jpg/960px-Meiji_Bridge%2C_Hiroshima.jpg", "page": "https://commons.wikimedia.org/wiki/File:Meiji_Bridge%2C_Hiroshima.jpg", "caption": "広島市の元安川（太田川が分かれた川）", "credit": "写真：Braveheart／CC BY-SA 4.0（Wikimedia Commons）"},
        "江の川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c8/Gonokawa_River_from_train_of_Sanko_Line_16.jpg/960px-Gonokawa_River_from_train_of_Sanko_Line_16.jpg", "page": "https://commons.wikimedia.org/wiki/File:Gonokawa_River_from_train_of_Sanko_Line_16.jpg", "caption": "三江線の車内から見た江の川", "credit": "写真：そらみみ／CC BY-SA 4.0（Wikimedia Commons）"},
        "自動車工業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/40/Mazda_factory_in_Hiroshima_Japan_The_east_front_gate.JPG/960px-Mazda_factory_in_Hiroshima_Japan_The_east_front_gate.JPG", "page": "https://commons.wikimedia.org/wiki/File:Mazda_factory_in_Hiroshima_Japan_The_east_front_gate.JPG", "caption": "広島市の自動車工場の門", "credit": "写真：Taisyo／CC BY 3.0（Wikimedia Commons）"},
        "カキ養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e7/Keyvisual_001.jpg/960px-Keyvisual_001.jpg", "page": "https://commons.wikimedia.org/wiki/File:Keyvisual_001.jpg", "caption": "広島県のカキの養殖いかだ", "credit": "写真：内閣官房内閣広報室／CC BY 4.0（Wikimedia Commons）"},
    },
    "35": {
        "関門海峡": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/99/Kanmon_Straits_20240428_111957.jpg/960px-Kanmon_Straits_20240428_111957.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kanmon_Straits_20240428_111957.jpg", "caption": "関門橋と関門海峡", "credit": "写真：Ka23 13／CC BY 4.0（Wikimedia Commons）"},
        "周南の石油化学": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d5/%E5%BE%B3%E5%B1%B1%E6%B9%BE%E3%81%8B%E3%82%89%E8%A6%8B%E3%81%9F%E3%83%88%E3%82%AF%E3%83%A4%E3%83%9E%E5%8D%97%E9%99%BD%E5%B7%A5%E5%A0%B4.jpg/960px-%E5%BE%B3%E5%B1%B1%E6%B9%BE%E3%81%8B%E3%82%89%E8%A6%8B%E3%81%9F%E3%83%88%E3%82%AF%E3%83%A4%E3%83%9E%E5%8D%97%E9%99%BD%E5%B7%A5%E5%A0%B4.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%BE%B3%E5%B1%B1%E6%B9%BE%E3%81%8B%E3%82%89%E8%A6%8B%E3%81%9F%E3%83%88%E3%82%AF%E3%83%A4%E3%83%9E%E5%8D%97%E9%99%BD%E5%B7%A5%E5%A0%B4.jpg", "caption": "徳山湾から見た周南市の工場", "credit": "写真：KUNIO MIURA／CC BY 3.0（Wikimedia Commons）"},
        "ふぐ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/26/Pufferfish_%E3%81%B5%E3%81%8F%28%E3%81%B5%E3%81%90%29_%282236090591%29.jpg/960px-Pufferfish_%E3%81%B5%E3%81%8F%28%E3%81%B5%E3%81%90%29_%282236090591%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Pufferfish_%E3%81%B5%E3%81%8F%28%E3%81%B5%E3%81%90%29_%282236090591%29.jpg", "caption": "下関で食べるふぐ料理", "credit": "写真：Yamaguchi Yoshiaki／CC BY-SA 2.0（Wikimedia Commons）"},
    },
    "36": {
        "吉野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/ca/Japan_National_Route_192_and_Yoshinogawa_River.JPG/960px-Japan_National_Route_192_and_Yoshinogawa_River.JPG", "page": "https://commons.wikimedia.org/wiki/File:Japan_National_Route_192_and_Yoshinogawa_River.JPG", "caption": "吉野川市の吉野川", "credit": "写真：Twilight2640／CC BY-SA 4.0（Wikimedia Commons）"},
        "剣山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/29/Mt.Tsurugisan.jpg/960px-Mt.Tsurugisan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Tsurugisan.jpg", "caption": "剣山", "credit": "写真：As6673／パブリックドメイン（Wikimedia Commons）"},
        "すだち": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/93/Ripe_sudachi_fruit.jpg/960px-Ripe_sudachi_fruit.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ripe_sudachi_fruit.jpg", "caption": "すだちの実", "credit": "写真：Davidals／CC BY 3.0（Wikimedia Commons）"},
        "鳴門わかめ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/01/WAKAME_en_s%C3%A9chage.jpg/960px-WAKAME_en_s%C3%A9chage.jpg", "page": "https://commons.wikimedia.org/wiki/File:WAKAME_en_s%C3%A9chage.jpg", "caption": "わかめを干しているところ（写真はフランス）", "credit": "写真：Captaindjo／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "37": {
        "讃岐平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/24/Sanuki-heiya_view_from_Izutama-jinja_Kotohira-gu01s5s4200.jpg/960px-Sanuki-heiya_view_from_Izutama-jinja_Kotohira-gu01s5s4200.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sanuki-heiya_view_from_Izutama-jinja_Kotohira-gu01s5s4200.jpg", "caption": "金刀比羅宮から見た讃岐平野", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
        "ため池を使う稲作": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d7/Mannolake1.JPG/960px-Mannolake1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Mannolake1.JPG", "caption": "日本最大のため池、満濃池", "credit": "写真：miea.system／CC BY-SA 4.0（Wikimedia Commons）"},
        "讃岐うどん": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5c/%E8%AE%83%E5%B2%90%E3%81%86%E3%81%A9%E3%82%93%28%E3%81%96%E3%82%8B%29.JPG/960px-%E8%AE%83%E5%B2%90%E3%81%86%E3%81%A9%E3%82%93%28%E3%81%96%E3%82%8B%29.JPG", "page": "https://commons.wikimedia.org/wiki/File:%E8%AE%83%E5%B2%90%E3%81%86%E3%81%A9%E3%82%93%28%E3%81%96%E3%82%8B%29.JPG", "caption": "讃岐うどん（ざる）", "credit": "写真：Ｔ／Ｙ／パブリックドメイン（Wikimedia Commons）"},
        "オリーブ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/Shodoshima_Olive_Park_Shodo_Island_Japan23bs34.jpg/960px-Shodoshima_Olive_Park_Shodo_Island_Japan23bs34.jpg", "page": "https://commons.wikimedia.org/wiki/File:Shodoshima_Olive_Park_Shodo_Island_Japan23bs34.jpg", "caption": "小豆島オリーブ公園のオリーブの木", "credit": "写真：663highland／CC BY 2.5（Wikimedia Commons）"},
    },
    "38": {
        "宇和海": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/72/%E5%AE%87%E5%92%8C%E6%B5%B7_-_panoramio_-_Yobito_KAYANUMA_%281%29.jpg/960px-%E5%AE%87%E5%92%8C%E6%B5%B7_-_panoramio_-_Yobito_KAYANUMA_%281%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:%E5%AE%87%E5%92%8C%E6%B5%B7_-_panoramio_-_Yobito_KAYANUMA_%281%29.jpg", "caption": "宇和海", "credit": "写真：Yobito KAYANUMA／CC BY-SA 3.0（Wikimedia Commons）"},
        "肱川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Ozu_Hiji_River_1.JPG/960px-Ozu_Hiji_River_1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Ozu_Hiji_River_1.JPG", "caption": "大洲市の肱川と大洲城", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
        "石鎚山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4a/Isiduti05.jpg/960px-Isiduti05.jpg", "page": "https://commons.wikimedia.org/wiki/File:Isiduti05.jpg", "caption": "西から見た石鎚山", "credit": "写真：Dokudami／CC BY-SA 3.0（Wikimedia Commons）"},
        "みかん": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0b/Okamurajima_mandarin_plantation_2021-08_ac_%281%29.jpg/960px-Okamurajima_mandarin_plantation_2021-08_ac_%281%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Okamurajima_mandarin_plantation_2021-08_ac_%281%29.jpg", "caption": "今治市の岡村島のみかん畑", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
        "今治の造船": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/93/ImabariShipbuilding-Dockyard.JPG/960px-ImabariShipbuilding-Dockyard.JPG", "page": "https://commons.wikimedia.org/wiki/File:ImabariShipbuilding-Dockyard.JPG", "caption": "今治市の造船所", "credit": "写真：妖精書士／パブリックドメイン（Wikimedia Commons）"},
        "真珠養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c3/Uwa_Sea_Pearl_Farm.JPG/960px-Uwa_Sea_Pearl_Farm.JPG", "page": "https://commons.wikimedia.org/wiki/File:Uwa_Sea_Pearl_Farm.JPG", "caption": "宇和海の真珠養殖のいかだ", "credit": "写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "39": {
        "高知平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/13/Oko_Castle_21.JPG/960px-Oko_Castle_21.JPG", "page": "https://commons.wikimedia.org/wiki/File:Oko_Castle_21.JPG", "caption": "岡豊城あとから見た高知平野", "credit": "写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）"},
        "渡川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f7/Shimanto_River_And_Iwama_Bridge_1.jpg/960px-Shimanto_River_And_Iwama_Bridge_1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Shimanto_River_And_Iwama_Bridge_1.jpg", "caption": "四万十川（渡川）の岩間沈下橋", "credit": "写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）"},
        "吉野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0c/%C5%8Cboke_and_Koboke_Valleys_20170122.jpg/960px-%C5%8Cboke_and_Koboke_Valleys_20170122.jpg", "page": "https://commons.wikimedia.org/wiki/File:%C5%8Cboke_and_Koboke_Valleys_20170122.jpg", "caption": "大歩危・小歩危の吉野川（写真は高知県から流れてきた徳島県側）", "credit": "写真：Suicasmo／CC BY-SA 4.0（Wikimedia Commons）"},
        "なすの促成栽培": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f3/Auberginen_Gew%C3%A4chshausanbau-Josef_Schlaghecken.jpg/960px-Auberginen_Gew%C3%A4chshausanbau-Josef_Schlaghecken.jpg", "page": "https://commons.wikimedia.org/wiki/File:Auberginen_Gew%C3%A4chshausanbau-Josef_Schlaghecken.jpg", "caption": "ビニールハウスでのなすづくり（写真はドイツ）", "credit": "写真：Schlaghecken Josef／CC BY-SA 4.0（Wikimedia Commons）"},
        "カツオ漁": {"src": "https://upload.wikimedia.org/wikipedia/commons/c/cb/Katsuwonus_pelamis_192965870.jpg", "page": "https://commons.wikimedia.org/wiki/File:Katsuwonus_pelamis_192965870.jpg", "caption": "カツオ", "credit": "写真：steve b／CC0（Wikimedia Commons）"},
    },
    "40": {
        "筑後平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/13/Chikugo_Plains_viewed_from_Zoyama_Castle.jpg/960px-Chikugo_Plains_viewed_from_Zoyama_Castle.jpg", "page": "https://commons.wikimedia.org/wiki/File:Chikugo_Plains_viewed_from_Zoyama_Castle.jpg", "caption": "女山から見た筑後平野", "credit": "写真：Saigen Jiro／CC0（Wikimedia Commons）"},
        "筑後川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/31/View_of_Chikugo_River_from_Suiten-gu.jpg/960px-View_of_Chikugo_River_from_Suiten-gu.jpg", "page": "https://commons.wikimedia.org/wiki/File:View_of_Chikugo_River_from_Suiten-gu.jpg", "caption": "久留米市の水天宮から見た筑後川", "credit": "写真：STA3816／CC BY-SA 4.0（Wikimedia Commons）"},
        "英彦山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/01/Hikosan_autumn_DSC_3797.jpg/960px-Hikosan_autumn_DSC_3797.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hikosan_autumn_DSC_3797.jpg", "caption": "紅葉の英彦山", "credit": "写真：gtknj／CC BY 2.0（Wikimedia Commons）"},
        "北九州の鉄鋼業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/eb/Higashida_First_Blast_Furnace.JPG/960px-Higashida_First_Blast_Furnace.JPG", "page": "https://commons.wikimedia.org/wiki/File:Higashida_First_Blast_Furnace.JPG", "caption": "北九州市八幡の東田第一高炉（記念物）", "credit": "写真：Kugel／パブリックドメイン（Wikimedia Commons）"},
        "いちご": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/76/Sembikiya_The_Amaou_%28Ama-oh%29_Strawberry_%284291003170%29.jpg/960px-Sembikiya_The_Amaou_%28Ama-oh%29_Strawberry_%284291003170%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sembikiya_The_Amaou_%28Ama-oh%29_Strawberry_%284291003170%29.jpg", "caption": "福岡県のいちご「あまおう」", "credit": "写真：Yusuke Kawasaki／CC BY 2.0（Wikimedia Commons）"},
    },
    "41": {
        "有明海": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/37/Ariake_Sea.jpg/960px-Ariake_Sea.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ariake_Sea.jpg", "caption": "有明海", "credit": "写真：Gpwitteveen／CC BY-SA 3.0（Wikimedia Commons）"},
        "のり養殖": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/15/Ariake_sea_nori_poles.jpg/960px-Ariake_sea_nori_poles.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ariake_sea_nori_poles.jpg", "caption": "太良町の有明海に立つのり養殖の支柱", "credit": "写真：misijp／CC BY-SA 2.0（Wikimedia Commons）"},
        "伊万里・有田焼": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/96/1934.98_-_Arita_Ware_Kakiemon_Floral-shaped_Bowl.jpg/960px-1934.98_-_Arita_Ware_Kakiemon_Floral-shaped_Bowl.jpg", "page": "https://commons.wikimedia.org/wiki/File:1934.98_-_Arita_Ware_Kakiemon_Floral-shaped_Bowl.jpg", "caption": "有田焼（柿右衛門様式）の鉢", "credit": "写真：Brooklyn Museum／CC0（Wikimedia Commons）"},
    },
    "42": {
        "九十九島": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/ba/Sasebo_Kujukushima_Islands_2010-08.JPG/960px-Sasebo_Kujukushima_Islands_2010-08.JPG", "page": "https://commons.wikimedia.org/wiki/File:Sasebo_Kujukushima_Islands_2010-08.JPG", "caption": "佐世保市の九十九島", "credit": "写真：At by At／CC BY-SA 3.0（Wikimedia Commons）"},
        "雲仙岳": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/99/Mount_Unzen_20021120-1.jpg/960px-Mount_Unzen_20021120-1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mount_Unzen_20021120-1.jpg", "caption": "空から見た雲仙岳（平成新山）", "credit": "写真：海上保安庁／表示（Attribution）（Wikimedia Commons）"},
        "びわ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/Japanese_Loquat%2C_Minamiboso_city%2C_Japan.jpg/960px-Japanese_Loquat%2C_Minamiboso_city%2C_Japan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Japanese_Loquat%2C_Minamiboso_city%2C_Japan.jpg", "caption": "びわの実（写真は千葉県南房総市）", "credit": "写真：Katorisi／CC BY-SA 4.0（Wikimedia Commons）"},
        "造船業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/18/Sasebo_Heavy_Industries_01.jpg/960px-Sasebo_Heavy_Industries_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sasebo_Heavy_Industries_01.jpg", "caption": "佐世保の造船所", "credit": "写真：Junta Iemura／CC BY 3.0（Wikimedia Commons）"},
    },
    "43": {
        "球磨川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b1/Kumagawa_Shiroishi.jpg/960px-Kumagawa_Shiroishi.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kumagawa_Shiroishi.jpg", "caption": "球磨川", "credit": "写真：Bakkai／CC BY-SA 3.0（Wikimedia Commons）"},
        "阿蘇山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b2/Mt.Aso_and_caldera01.jpg/960px-Mt.Aso_and_caldera01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Aso_and_caldera01.jpg", "caption": "北北西から見た阿蘇山とカルデラ", "credit": "写真：Miya.m／CC BY-SA 3.0（Wikimedia Commons）"},
        "肉牛の放牧": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/83/Yamanami_highway_ubuyama_01.JPG/960px-Yamanami_highway_ubuyama_01.JPG", "page": "https://commons.wikimedia.org/wiki/File:Yamanami_highway_ubuyama_01.JPG", "caption": "産山村の牧場で草を食べる牛", "credit": "写真：Miya.m／CC BY-SA 3.0（Wikimedia Commons）"},
        "トマト": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7d/Cherry_Tomato_on_Vine.JPG/960px-Cherry_Tomato_on_Vine.JPG", "page": "https://commons.wikimedia.org/wiki/File:Cherry_Tomato_on_Vine.JPG", "caption": "実ったミニトマト", "credit": "写真：JS／CC BY-SA 3.0（Wikimedia Commons）"},
    },
    "44": {
        "国東半島": {"src": "https://upload.wikimedia.org/wikipedia/commons/7/7a/Kunisaki_Peninsula_STS068-253-7.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kunisaki_Peninsula_STS068-253-7.jpg", "caption": "宇宙から見た国東半島と姫島", "credit": "写真：NASA／パブリックドメイン（Wikimedia Commons）"},
        "大野川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/12/Ono-gawa_Inukai.jpg/960px-Ono-gawa_Inukai.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ono-gawa_Inukai.jpg", "caption": "豊後大野市犬飼の大野川", "credit": "写真：Bakkai／CC BY 3.0（Wikimedia Commons）"},
        "くじゅう連山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8e/Kuju_Mountains_%2852999620392%29.jpg/960px-Kuju_Mountains_%2852999620392%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kuju_Mountains_%2852999620392%29.jpg", "caption": "くじゅう連山", "credit": "写真：Raita Futo／CC BY 2.0（Wikimedia Commons）"},
        "英彦山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/94/Mt.Hikosan.jpg/960px-Mt.Hikosan.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Hikosan.jpg", "caption": "英彦山", "credit": "写真：Antake／CC BY-SA 3.0（Wikimedia Commons）"},
        "原木しいたけ": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/04/Logs_for_cutivated_shiitake_at_Kunigami_Village_Industrial_Festival_202601.jpg/960px-Logs_for_cutivated_shiitake_at_Kunigami_Village_Industrial_Festival_202601.jpg", "page": "https://commons.wikimedia.org/wiki/File:Logs_for_cutivated_shiitake_at_Kunigami_Village_Industrial_Festival_202601.jpg", "caption": "しいたけを育てる原木（写真は沖縄県）", "credit": "写真：Kugel／CC BY-SA 4.0（Wikimedia Commons）"},
        "臨海部の鉄鋼業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a6/Oita_coastal_industrial_zone.jpg/960px-Oita_coastal_industrial_zone.jpg", "page": "https://commons.wikimedia.org/wiki/File:Oita_coastal_industrial_zone.jpg", "caption": "大分市の臨海工業地帯", "credit": "写真：Tabitan／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "45": {
        "宮崎平野": {"src": "https://upload.wikimedia.org/wikipedia/commons/c/c2/Miyazaki_Plain_Relief_Map%2C_SRTM-1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Miyazaki_Plain_Relief_Map%2C_SRTM-1.jpg", "caption": "宮崎平野の地形図（土地の高さ）", "credit": "写真：Batholith／パブリックドメイン（Wikimedia Commons）"},
        "大淀川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/38/Ooyodogawa_River_Miyazaki_Gion_01.jpg/960px-Ooyodogawa_River_Miyazaki_Gion_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ooyodogawa_River_Miyazaki_Gion_01.jpg", "caption": "宮崎市の大淀川", "credit": "写真：Sanjo／パブリックドメイン（Wikimedia Commons）"},
        "霧島山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f1/Kirishima_mountains_%2852018968884%29.jpg/960px-Kirishima_mountains_%2852018968884%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kirishima_mountains_%2852018968884%29.jpg", "caption": "霧島の山々", "credit": "写真：Raita Futo／CC BY 2.0（Wikimedia Commons）"},
        "祖母山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f8/Mt.Sobo.jpg/960px-Mt.Sobo.jpg", "page": "https://commons.wikimedia.org/wiki/File:Mt.Sobo.jpg", "caption": "西北西から見た祖母山", "credit": "写真：As6673／パブリックドメイン（Wikimedia Commons）"},
        "ピーマンの促成栽培": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/Piiman_green_pepper-garden.jpg/960px-Piiman_green_pepper-garden.jpg", "page": "https://commons.wikimedia.org/wiki/File:Piiman_green_pepper-garden.jpg", "caption": "ピーマンの実", "credit": "写真：Fukuda Yasuo／CC BY 2.0（Wikimedia Commons）"},
        "ブロイラーの飼育": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f9/Broiler_Chickens_001.jpg/960px-Broiler_Chickens_001.jpg", "page": "https://commons.wikimedia.org/wiki/File:Broiler_Chickens_001.jpg", "caption": "鶏舎で育つブロイラー（写真は外国）", "credit": "写真：Icem4k／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "46": {
        "薩摩半島": {"src": "https://upload.wikimedia.org/wikipedia/commons/7/7b/Satsuma_Peninsula_Kagoshima_Japan_SRTM.jpg", "page": "https://commons.wikimedia.org/wiki/File:Satsuma_Peninsula_Kagoshima_Japan_SRTM.jpg", "caption": "薩摩半島の地形図（土地の高さ）", "credit": "写真：っ／パブリックドメイン（Wikimedia Commons）"},
        "川内川": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Sendai_River_ac.jpg/960px-Sendai_River_ac.jpg", "page": "https://commons.wikimedia.org/wiki/File:Sendai_River_ac.jpg", "caption": "薩摩川内市を流れる川内川", "credit": "写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）"},
        "さつまいも": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0a/Kagoshima-Ibusuki_Sweet-potatoes-field.jpg/960px-Kagoshima-Ibusuki_Sweet-potatoes-field.jpg", "page": "https://commons.wikimedia.org/wiki/File:Kagoshima-Ibusuki_Sweet-potatoes-field.jpg", "caption": "指宿市のさつまいも畑と開聞岳", "credit": "写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）"},
        "養豚": {"src": "https://upload.wikimedia.org/wikipedia/commons/d/dd/Berkshire_pigs_-_geograph.org.uk_-_578139.jpg", "page": "https://commons.wikimedia.org/wiki/File:Berkshire_pigs_-_geograph.org.uk_-_578139.jpg", "caption": "黒豚（バークシャー種）の親子（写真はイギリス）", "credit": "写真：Evelyn Simak／CC BY-SA 2.0（Wikimedia Commons）"},
        "茶": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/Tea_Plantation_in_Chiran_01.jpg/960px-Tea_Plantation_in_Chiran_01.jpg", "page": "https://commons.wikimedia.org/wiki/File:Tea_Plantation_in_Chiran_01.jpg", "caption": "南九州市知覧の茶畑", "credit": "写真：Naokijp／CC BY-SA 4.0（Wikimedia Commons）"},
    },
    "47": {
        "沖縄本島": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3d/Okinawa_Island-ISS042.jpg/960px-Okinawa_Island-ISS042.jpg", "page": "https://commons.wikimedia.org/wiki/File:Okinawa_Island-ISS042.jpg", "caption": "宇宙から見た沖縄本島", "credit": "写真：NASA／パブリックドメイン（Wikimedia Commons）"},
        "さとうきび": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/55/Sugarcane_field_near_Chinen-misaki_South_Beach.JPG/960px-Sugarcane_field_near_Chinen-misaki_South_Beach.JPG", "page": "https://commons.wikimedia.org/wiki/File:Sugarcane_field_near_Chinen-misaki_South_Beach.JPG", "caption": "南城市の知念岬近くのさとうきび畑", "credit": "写真：そらみみ／CC BY-SA 4.0（Wikimedia Commons）"},
        "観光業": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/47/Okinawa_Aquarium.jpg/960px-Okinawa_Aquarium.jpg", "page": "https://commons.wikimedia.org/wiki/File:Okinawa_Aquarium.jpg", "caption": "沖縄美ら海水族館の大水槽", "credit": "写真：Jordy Meow／CC BY-SA 3.0（Wikimedia Commons）"},
        "パイナップル": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/66/Pineapples_for_visitors_of_the_Higashi_Village_Summer_Festival_202608.jpg/960px-Pineapples_for_visitors_of_the_Higashi_Village_Summer_Festival_202608.jpg", "page": "https://commons.wikimedia.org/wiki/File:Pineapples_for_visitors_of_the_Higashi_Village_Summer_Festival_202608.jpg", "caption": "東村のお祭りでならぶパイナップル", "credit": "写真：Kugel／CC BY-SA 4.0（Wikimedia Commons）"},
    },
}

# 県章の由来から加えた山の写真（Wikimedia Commons）。
FEATURE_PHOTOS.setdefault("10", {}).update({
    "榛名山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d5/Mount_Haruna_view_from_Hokkitsu_Onsen_Tachibana_no_sato_Shiroyama.jpg/960px-Mount_Haruna_view_from_Hokkitsu_Onsen_Tachibana_no_sato_Shiroyama.jpg",
              "page": "https://commons.wikimedia.org/wiki/File:Mount_Haruna_view_from_Hokkitsu_Onsen_Tachibana_no_sato_Shiroyama.jpg",
              "caption": "渋川市から見た榛名山", "credit": "写真：Qurren／CC BY-SA 4.0（Wikimedia Commons）"},
    "妙義山": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5b/Mt-myogi-in-summer.jpg/960px-Mt-myogi-in-summer.jpg",
              "page": "https://commons.wikimedia.org/wiki/File:Mt-myogi-in-summer.jpg",
              "caption": "南から見た妙義山のごつごつした岩山", "credit": "写真：Jesse Fuller／GFDL（Wikimedia Commons）"},
})
FEATURE_PHOTOS.setdefault("46", {}).update({
    "桜島": {"src": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/43/Sakurajima_from_kagoshima.jpg/960px-Sakurajima_from_kagoshima.jpg",
            "page": "https://commons.wikimedia.org/wiki/File:Sakurajima_from_kagoshima.jpg",
            "caption": "鹿児島市から見た桜島", "credit": "写真：Douglas Perkins／パブリックドメイン（Wikimedia Commons）"},
})


DISCOVERY = {
    pid: {**{key: info[key] for key in ("name", "reading", "capital", "capital_reading", "land", "land_reading", "kind", "climate")},
          "capital_point": project(pid, CAPITAL_POINTS[pid]),
          "land_point": project(pid, info["place"]), "questions": prefecture_quiz(pid),
          "question_pool": prefecture_question_pool(pid, prefecture_quiz(pid)),
          "photos": FEATURE_PHOTOS.get(pid, {}),
          "emblem": {**EMBLEMS[pid], "label": emblem_label(info["name"], pid),
                     "reading": emblem_reading(info["name"], pid), "meaning": EMBLEM_MEANINGS[pid],
                     "near": sorted((other for other in PREFECTURE_INFO if other != pid),
                                    key=lambda other: (region_of(other)[0] != region_of(pid)[0],
                                                       abs(int(other) - int(pid))))[:6]},
          "land_notes": LAND_NOTES.get(pid, {}),
          "previous_questions": [
              {**q, "prompt": prefecture_prompt(info["name"], q["prompt"])} for q in EXAM_QUESTIONS[pid]
          ],
          "industry_stories": EXAM_STORIES[pid], "seas": SEA_LABELS.get(pid, []),
          "land_overlay": LAND_OVERLAYS.get(pid),
          "core_rivers": [feature["name"] for feature in VERIFIED_MAP[pid]["rivers"]
                          if feature["name"] in CORE_RIVERS or feature["name"] == info["land"]],
          "core_peaks": [feature["name"] for feature in VERIFIED_MAP[pid]["peaks"]
                         if re.split("[（＜]", feature["name"])[0] in CORE_PEAKS
                         or feature["name"].startswith(info["land"])],
          "land_neighbors": LAND_NEIGHBORS.get(pid, []),
          "sea_neighbors": SEA_NEIGHBORS.get(pid, []), **VERIFIED_MAP[pid]}
    for pid, info in PREFECTURE_INFO.items()
}


# ---------------------------------------------------------------------------
# 初級・中級・上級。級が上がるほど、1つの県で紹介する内容と問題を増やす。
# 説明文は地図・統計で確かめた事実をもとに、このアプリのために書いたもの。
# ---------------------------------------------------------------------------
LEVEL_VERSION = "geography-prefecture-discovery-8"
LEVELS = (
    # level, key, label, question count
    (1, "beginner", "初級", 5),
    (2, "intermediate", "中級", 7),
    (3, "advanced", "上級", 9),
)
PLANNED_LEVELS = {}
MAX_LEVEL = max(level for level, *_ in LEVELS)
LEVEL_LABELS = {level: label for level, _, label, _ in LEVELS}
LEVEL_COUNTS = {level: count for level, _, _, count in LEVELS}
# Tabs shown while exploring. The capital tab is always shown; the quiz opens after every other visible tab.
STORY_TABS = ("industry", "factory", "coast", "transport", "nature")
TAB_LABELS = {"capital": "県庁", "land": "地形", "coast": "海・島", "industry": "産業・特産品",
              "factory": "工業", "transport": "交通", "nature": "国立公園"}
FEATURE_KEYS = ("capital", "land", "coast", "industry", "factory", "transport", "nature")
SKILLS.update({
    "coast": "半島・湾・島などの海と島",
    "factory": "工業と伝統工芸",
    "transport": "新幹線・空港・橋などの交通",
    "nature": "国立公園",
})
# The skill for each tab's questions. Landforms in the land tab use the existing "map" skill.
TAB_SKILLS = {"land": "map", "industry": "industry", "factory": "factory", "coast": "coast",
              "transport": "transport", "nature": "nature"}

LEVEL_ROWS = """
land|山脈|2|日高山脈|ひだかさんみゃく|01|42.7194,142.6828||北海道の南を、背骨のように南北にのびる山なみです。けわしい山が続き、えりも岬で海に落ちます。|北海道の南に、南北にのびる山脈
land|山地|3|夕張山地|ゆうばりさんち|01|43.2358,142.2836||石狩平野と十勝平野のあいだにある山地です。かつては石炭がたくさんとれました。|かつて石炭がたくさんとれた、北海道の山地
land|平野|2|石狩平野|いしかりへいや|01|43.0000,141.6667||石狩川が運んだ土でできた、北海道でいちばん広い平野です。土地を改良して、米づくりができるようになりました。|石狩川の下流に広がる、北海道でいちばん広い平野
land|平野|2|十勝平野|とかちへいや|01|42.9200,143.2000||広くて平らな畑が続く平野です。大きな機械を使って、じゃがいもや小麦、てんさいを育てます。|大きな機械で畑作をする、北海道の東の平野
land|盆地|3|上川盆地|かみかわぼんち|01|43.7500,142.5833||大雪山のふもとにある盆地で、旭川市があります。夏は気温が上がるので、北海道でも米づくりがさかんです。|石狩川の上流にあり、夏に気温が上がって米づくりがさかんな盆地
land|湖|2|サロマ湖|さろまこ|01|44.1333,143.8333||オホーツク海の近くにある、北海道でいちばん大きな湖です。海とつながっていて、ホタテガイやカキを育てています。|オホーツク海とつながり、ホタテガイを育てる湖
land|湖|3|摩周湖|ましゅうこ|01|43.5833,144.5333||火山の噴火でできたくぼみに水がたまった湖です。水がとてもすきとおっていることで知られます。|水がとてもすきとおっている、火山でできた湖
land|湖|3|洞爺湖|とうやこ|01|42.5833,140.8500||火山の噴火でできたくぼみに水がたまった湖です。近くの有珠山は今も活動している火山です。|有珠山の近くにある、火山でできた湖
land|山|1|羊蹄山|ようていざん|01|42.8267,140.8114||形が富士山に似ているので「蝦夷富士」とよばれる山です。|富士山に形が似ていて「蝦夷富士」とよばれる山
land|山地|2|白神山地|しらかみさんち|02 05|40.4700,140.1300||青森県と秋田県にまたがる山地です。ぶなの林が広く残り、世界自然遺産になっています。|ぶなの林が残り、世界自然遺産になっている山地
land|湖|2|十和田湖|とわだこ|02 05|40.4647,140.8772||青森県と秋田県の境にある、火山でできた湖です。奥入瀬渓流の流れのはじまりです。|青森県と秋田県の境にある、火山でできた湖
land|山脈|2|奥羽山脈|おううさんみゃく|02 03 04 05 06 07|39.8500,141.0000||東北地方のまん中を、南北に長くのびる日本でいちばん長い山脈です。東北地方を太平洋側と日本海側に分けています。|東北地方のまん中を南北にのびる、日本でいちばん長い山脈
land|山地|3|北上高地|きたかみこうち|03|40.0000,142.0000||岩手県の東にある、なだらかな山地です。海側では三陸海岸の入り組んだ海岸になります。|岩手県の東にある、なだらかな高地
land|盆地|3|北上盆地|きたかみぼんち|03|39.4000,141.1000||北上川にそって南北に長くのびる盆地です。盛岡市があり、米づくりがさかんです。|北上川にそって南北にのびる、盛岡市がある盆地
land|山地|2|出羽山地|でわさんち|05 06|39.0992,140.0489||秋田県と山形県の日本海側にある山地です。奥羽山脈とならんで南北にのびています。|秋田県と山形県の日本海側を南北にのびる山地
land|平野|2|秋田平野|あきたへいや|05|39.7502,140.0771||雄物川の下流に広がる平野で、秋田市があります。米づくりがさかんです。|雄物川の下流に広がる、秋田市がある平野
land|湖|2|田沢湖|たざわこ|05|39.7250,140.6614||日本でいちばん深い湖です。深さは400メートルをこえます。|日本でいちばん深い湖
land|湖|3|八郎潟|はちろうがた|05|39.9167,140.0167||昔は日本で2番目に大きな湖でした。水をぬいて陸地にする干拓で、広い田んぼの大潟村ができました。|干拓で大潟村の田んぼになった、かつての大きな湖
land|平野|2|庄内平野|しょうないへいや|06|38.8333,139.9167||最上川の下流に広がる平野で、日本有数の米どころです。酒田港から米を運び出しました。|最上川の下流に広がる、日本有数の米どころ
land|盆地|2|米沢盆地|よねざわぼんち|06|38.0000,140.0833||最上川の上流にある盆地です。米沢牛やりんごの産地として知られます。|最上川の上流にあり、米沢牛で知られる盆地
land|盆地|3|新庄盆地|しんじょうぼんち|06|38.7667,140.2667||最上川の中流にある盆地です。雪が多く、米づくりがさかんです。|最上川の中流にある、雪の多い盆地
land|湖|2|猪苗代湖|いなわしろこ|07|37.4833,140.1000||福島県のまん中にある大きな湖です。水を安積疏水で郡山の方へ引いて、田んぼを広げました。|安積疏水で郡山に水を送った、福島県の大きな湖
land|盆地|3|郡山盆地|こおりやまぼんち|07|37.4000,140.3800||阿武隈川の中流にある盆地です。猪苗代湖から水を引いて、米づくりがさかんになりました。|猪苗代湖から水を引いて米づくりがさかんになった盆地
land|山地|3|阿武隈高地|あぶくまこうち|07|37.1056,140.6689||福島県の東にある、なだらかな高地です。西側を阿武隈川が流れます。|福島県の東にある、なだらかな高地
land|平野|1|関東平野|かんとうへいや|08 09 10 11 12 13 14|36.0000,140.0000||日本でいちばん広い平野です。東京などの大きな都市があり、たくさんの人がくらしています。|日本でいちばん広い平野
land|台地|2|下総台地|しもうさだいち|12|35.7625,140.3860||千葉県の北にある台地です。水はけがよいので、落花生やにんじんなどの畑作がさかんです。|千葉県の北にあり、落花生の畑が多い台地
land|台地|2|武蔵野|むさしの|11 13|35.7500,139.4500||東京都から埼玉県にかけて広がる台地です。火山灰が積もった関東ローム層でできています。|東京都から埼玉県に広がる、関東ローム層の台地
land|湖|2|芦ノ湖|あしのこ|14|35.2097,139.0044||箱根の山にある、火山でできた湖です。晴れた日は富士山が見えます。|箱根の山にある、火山でできた湖
land|山|1|浅間山|あさまやま|10 20|36.4064,138.5231||群馬県と長野県の境にある、今も活動している火山です。|群馬県と長野県の境にある、今も活動している火山
land|山脈|2|越後山脈|えちごさんみゃく|07 10 15|37.8333,139.8333||新潟県と、福島県・群馬県の境にある山脈です。冬は日本海からの風で、たくさん雪が降ります。|新潟県と群馬県・福島県の境にある山脈
land|平野|2|富山平野|とやまへいや|16|36.6667,137.1667||立山の雪どけ水が流れる川がつくった平野です。水が豊かで米づくりがさかんです。|立山からの川がつくった、富山県の平野
land|山脈|2|飛騨山脈|ひださんみゃく|16 20 21|36.2892,137.6481||3000メートル級の山が連なり、「北アルプス」とよばれます。立山や槍ヶ岳があります。|立山や槍ヶ岳があり「北アルプス」とよばれる山脈
land|山脈|2|木曽山脈|きそさんみゃく|20|35.7894,137.8044||長野県の南にある山脈で、「中央アルプス」とよばれます。|「中央アルプス」とよばれる山脈
land|山脈|2|赤石山脈|あかいしさんみゃく|19 20 22|35.6747,138.0400||長野県・山梨県・静岡県にまたがる山脈で、「南アルプス」とよばれます。日本で2番目に高い北岳があります。|北岳があり「南アルプス」とよばれる山脈
land|盆地|3|松本盆地|まつもとぼんち|20|36.2500,137.9300||飛騨山脈のふもとにある盆地で、松本市があります。|飛騨山脈のふもとにあり、松本市がある盆地
land|盆地|3|長野盆地|ながのぼんち|20|36.6487,138.1947||千曲川にそって広がる盆地で、長野市があります。りんごの栽培がさかんです。|千曲川にそって広がり、りんごが多くとれる盆地
land|湖|2|諏訪湖|すわこ|20|36.0492,138.0853||長野県のまん中にある湖です。まわりの諏訪市や岡谷市では、時計やカメラなど細かい機械づくりが発達しました。|まわりで精密機械工業が発達した、長野県の湖
land|山|1|八ヶ岳|やつがたけ|19 20|35.9708,138.3700||山梨県と長野県にまたがる山々です。ふもとの野辺山原では夏にレタスなどの高原野菜を育てます。|ふもとの野辺山原で高原野菜を育てる、山梨県と長野県の山々
land|平野|2|濃尾平野|のうびへいや|21 23|35.2500,136.8330||木曽川・長良川・揖斐川が流れる平野です。川より低い土地では、まわりを堤防でかこんだ輪中が見られます。|木曽三川が流れ、輪中が見られる平野
land|湖|2|浜名湖|はまなこ|22|34.7411,137.5697||海とつながった湖で、うなぎの養殖で知られます。|うなぎの養殖で知られる、静岡県の湖
land|山脈|2|鈴鹿山脈|すずかさんみゃく|24 25|35.1786,136.4150||三重県と滋賀県の境に南北にのびる山脈です。|三重県と滋賀県の境にある山脈
land|山地|2|紀伊山地|きいさんち|24 29 30|34.1736,135.9075||紀伊半島の大部分をしめる、けわしい山地です。雨が多く、すぎやひのきの林業がさかんです。|紀伊半島の大部分をしめ、林業がさかんな山地
land|盆地|2|京都盆地|きょうとぼんち|26|34.9000,135.7500||京都市がある盆地です。夏は暑く冬は寒いのが特徴です。|京都市があり、夏暑く冬寒い盆地
land|盆地|2|奈良盆地|ならぼんち|29|34.5763,135.7831||奈良県の北にある盆地です。昔、日本の都の平城京がおかれました。|昔、平城京がおかれた盆地
land|山地|2|中国山地|ちゅうごくさんち|31 32 33 34 35|35.3711,133.5464||中国地方を東西にのびる、なだらかな山地です。山陰と山陽を分けています。|中国地方を東西にのび、山陰と山陽を分ける山地
land|湖|2|中海|なかうみ|31 32|35.4667,133.2000||島根県と鳥取県にまたがる湖です。宍道湖とつながっていて、海水がまじっています。|宍道湖とつながり、島根県と鳥取県にまたがる湖
land|台地|3|秋吉台|あきよしだい|35|34.2422,131.2983||石灰岩でできた日本最大級のカルスト台地です。地下には秋芳洞という大きな鍾乳洞があります。|地下に秋芳洞がある、石灰岩でできた台地
land|山地|2|四国山地|しこくさんち|36 37 38 39|33.7675,133.1150||四国を東西にのびるけわしい山地です。石鎚山や剣山があります。|四国を東西にのびる、けわしい山地
land|平野|3|筑紫平野|つくしへいや|40 41|33.3333,130.5000||筑後川の下流に広がる、九州でいちばん大きな平野です。米と麦の二毛作がさかんです。|筑後川の下流に広がる、九州でいちばん大きな平野
land|山地|3|筑紫山地|つくしさんち|40|33.4364,130.3686||福岡県の北のほうに広がる山地です。|福岡県の北に広がる山地
land|山|1|雲仙岳|うんぜんだけ|42|32.7613,130.2987||島原半島にある火山です。1990年代に噴火して、大きな被害が出ました。|島原半島にある火山
land|山地|2|九州山地|きゅうしゅうさんち|43 44 45|32.8000,131.3000||九州の中央を北東から南西にのびる、けわしい山地です。|九州の中央にのびる、けわしい山地
land|平野|3|八代平野|やつしろへいや|43|32.5076,130.6017||球磨川の下流にある平野です。たたみ表の材料になるい草の産地です。|い草の産地として知られる、熊本県の平野
land|台地|3|シラス台地|しらすだいち|46|31.4000,130.8500||火山灰が厚く積もってできた台地です。水を通しやすく米づくりに向かないため、さつまいもや茶の畑や畜産がさかんです。|火山灰が積もってでき、さつまいもや畜産がさかんな台地
land|台地|3|笠野原|かさのはら|46|31.4200,130.8600||鹿児島県の大隅半島にあるシラス台地です。用水を引いて、畑作ができるようになりました。|大隅半島にある、シラス台地の代表
land|湖|2|富士五湖|ふじごこ|19|35.5000,138.7600|富士山の北のふもと|富士山の北のふもとにある、山中湖・河口湖・西湖・精進湖・本栖湖の5つの湖です。富士山の噴火で流れた溶岩が川をせき止めてできました。|富士山の北のふもとにある、5つの湖をまとめた名前
land|扇状地|3|甲府盆地の扇状地|こうふぼんちのせんじょうち|19|35.6800,138.6200|甲府盆地のふち|山から川が運んだ砂や石が、扇の形に積もった土地です。水はけがよく、ぶどうやももの畑に使われています。|川が運んだ砂や石が扇の形に積もった、水はけのよい土地
land|輪中|3|輪中|わじゅう|21|35.2000,136.6500|濃尾平野の南部|木曽川・長良川・揖斐川が集まる低い土地で、洪水から村を守るため、まわりを堤防で囲んだ集落です。|洪水から村を守るため、まわりを堤防で囲んだ集落
land|川|3|瀬田川|せたがわ|25|34.9700,135.9100|大津市|琵琶湖から流れ出るただ1つの川で、京都府で宇治川、大阪府で淀川と名前を変えます。|琵琶湖から流れ出るただ1つの川
coast|半島|2|知床半島|しれとこはんとう|01|44.0333,145.0833||北海道の東につき出た半島です。手つかずの自然が残り、世界自然遺産になっています。冬は流氷が来ます。|世界自然遺産になっている、北海道の東の半島
coast|半島|3|根室半島|ねむろはんとう|01|43.3853,145.8167||北海道の東のはしの半島で、先に納沙布岬があります。すぐ近くに北方領土の島々が見えます。|北方領土の島々が近くに見える半島
coast|半島|3|渡島半島|おしまはんとう|01|41.8500,140.3000||北海道の南西につき出た大きな半島で、函館市があります。|北海道の南西につき出し、函館市がある半島
coast|湾|3|内浦湾|うちうらわん|01|42.3333,140.5833||北海道の南にある、まるい形の湾です。ホタテガイの養殖がさかんです。|北海道の南にある、まるい形の湾
coast|島|2|利尻島|りしりとう|01|45.1667,141.2500||北海道の北の日本海にうかぶ、利尻山がそびえる島です。こんぶの産地です。|利尻山がそびえ、こんぶがとれる島
coast|島|2|択捉島|えとろふとう|01|45.2250,147.8750||日本の北のはしの島で、北方領土のひとつです。今はロシアが占領していて、日本は返すように求めています。|日本の北のはしの島
coast|島|3|国後島|くなしりとう|01|44.0265,145.8625||北方領土のひとつで、根室半島や知床半島から見える近さにあります。|知床半島から見える、北方領土の島
coast|海峡|3|津軽海峡|つがるかいきょう|01 02|41.5083,140.6667||北海道と本州のあいだの海峡です。海の下を青函トンネルが通っています。|北海道と本州のあいだにある海峡
coast|半島|2|下北半島|しもきたはんとう|02|41.3356,140.9983||青森県の北東につき出た、斧のような形の半島です。先に大間崎があり、まぐろ漁で知られます。|斧のような形をした、青森県の半島
coast|半島|3|津軽半島|つがるはんとう|02|40.9500,140.4833||青森県の北西につき出た半島です。下北半島と向かい合い、間に陸奥湾があります。|下北半島と向かい合う、青森県の北西の半島
coast|湾|2|陸奥湾|むつわん|02|41.0639,140.8917||下北半島と津軽半島にかこまれた湾です。波がおだやかで、ホタテガイの養殖がさかんです。|下北半島と津軽半島にかこまれ、ホタテガイを育てる湾
coast|海岸|2|三陸海岸|さんりくかいがん|03 04|39.9706,141.9542||入り江が多く、のこぎりの歯のように入り組んだリアス海岸です。波のおだやかな湾で、わかめやカキを育てます。|のこぎりの歯のように入り組んだ、東北の太平洋側の海岸
coast|半島|3|牡鹿半島|おしかはんとう|04|38.3500,141.4833||宮城県の太平洋につき出た半島です。近くに石巻漁港があります。|石巻漁港の近くにある、宮城県の半島
coast|湾|2|松島湾|まつしまわん|04|38.3556,141.0764||松の生えた島がたくさんうかぶ湾で、日本三景のひとつ「松島」があります。カキの養殖もさかんです。|日本三景の松島がある湾
coast|湾|3|仙台湾|せんだいわん|04|38.1500,141.1333||宮城県の海岸に広がる大きな湾です。湾の中に石巻港があります。|宮城県にある大きな湾で、石巻港がある湾
coast|半島|3|男鹿半島|おがはんとう|05|40.0067,139.7008||秋田県の日本海につき出た半島です。大みそかの行事「なまはげ」で知られます。|「なまはげ」の行事で知られる半島
coast|浜|2|九十九里浜|くじゅうくりはま|12|35.5290,140.4520||千葉県の太平洋側に、約66キロメートルも続く砂浜です。いわし漁で知られてきました。|千葉県に約66キロメートル続く砂浜
coast|半島|1|房総半島|ぼうそうはんとう|12|35.3386,140.1472||千葉県の大部分をしめる半島です。冬もあたたかく、花やなのはなを育てています。|千葉県の大部分をしめ、冬もあたたかい半島
coast|岬|2|犬吠埼|いぬぼうさき|12|35.7078,140.8695||関東地方のいちばん東のはしにある岬です。白い灯台があります。|関東地方のいちばん東のはしの岬
coast|湾|1|東京湾|とうきょうわん|12 13 14|35.4167,139.7833||房総半島と三浦半島にかこまれた湾です。まわりに大きな港や工場が集まっています。|房総半島と三浦半島にかこまれた湾
coast|島|2|伊豆大島|いずおおしま|13|34.7386,139.3994||伊豆諸島でいちばん大きな島で、三原山という火山があります。東京都の島です。|三原山がある、伊豆諸島でいちばん大きな島
coast|島|2|小笠原諸島|おがさわらしょとう|13|27.0778,142.2167||東京から1000キロメートルほど南にある島々です。めずらしい生き物が多く、世界自然遺産になっています。|東京から南に遠くはなれ、世界自然遺産になっている島々
coast|島|3|沖ノ鳥島|おきのとりしま|13|20.4255,136.0812||日本のいちばん南のはしの島です。波でけずられないよう、まわりをコンクリートで守っています。|日本のいちばん南のはしの島
coast|島|3|南鳥島|みなみとりしま|13|24.2867,153.9806||日本のいちばん東のはしの島です。|日本のいちばん東のはしの島
coast|半島|2|三浦半島|みうらはんとう|14|35.2333,139.6667||神奈川県の南につき出た半島です。だいこんやキャベツなどの野菜づくりと、まぐろの水あげで知られます。|だいこんの産地で、東京湾と相模湾を分ける半島
coast|湾|2|相模湾|さがみわん|14|35.2000,139.4000||神奈川県の南に広がる湾です。しらす漁がさかんです。|しらす漁がさかんな、神奈川県の湾
coast|島|1|佐渡島|さどがしま|15|38.0333,138.3667||新潟県の日本海にうかぶ大きな島です。トキの保護センターがあり、昔は金山から金がたくさんとれました。|トキの保護で知られ、昔は金がとれた島
coast|湾|2|富山湾|とやまわん|16|36.8300,137.1700||富山県の北にある深い湾です。ホタルイカ漁や、蜃気楼が見えることで知られます。|ホタルイカ漁や蜃気楼で知られる湾
coast|半島|1|能登半島|のとはんとう|17|37.2566,136.8786||石川県の北の日本海に大きくつき出た半島です。北部の輪島市では輪島塗がつくられます。|輪島塗の輪島市がある、日本海につき出た半島
coast|湾|2|若狭湾|わかさわん|18 26|35.7214,135.6602||福井県と京都府にまたがるリアス海岸の湾です。原子力発電所が集まっていて「原発銀座」とよばれます。|原子力発電所が集まる、リアス海岸の湾
coast|半島|1|伊豆半島|いずはんとう|22|34.9000,138.9500||静岡県の東につき出た半島です。温泉が多く、たくさんの人が観光に来ます。|温泉が多い、静岡県の東の半島
coast|湾|2|駿河湾|するがわん|22|34.8000,138.5000||静岡県にある日本でいちばん深い湾です。焼津港はまぐろやかつおの水あげで知られます。|焼津港がある、日本でいちばん深い湾
coast|半島|2|渥美半島|あつみはんとう|23|34.6667,137.2667||愛知県の南につき出た半島です。温室で電照菊やメロンを育てています。|電照菊の栽培で知られる半島
coast|半島|3|知多半島|ちたはんとう|23|34.6964,136.9735||愛知県の伊勢湾につき出た半島です。海の上に中部国際空港があります。|中部国際空港の近くにある、伊勢湾につき出た半島
coast|湾|2|伊勢湾|いせわん|23 24|34.7500,136.7500||愛知県と三重県にかこまれた湾です。名古屋港があり、まわりに中京工業地帯が広がります。|名古屋港があり、まわりに中京工業地帯が広がる湾
coast|湾|3|三河湾|みかわわん|23|34.7500,137.0833||渥美半島と知多半島にかこまれた湾です。|渥美半島と知多半島にかこまれた湾
coast|半島|2|志摩半島|しまはんとう|24|34.3722,136.8333||三重県の東につき出た半島で、入り組んだリアス海岸が続きます。伊勢神宮が近くにあります。|伊勢神宮の近くにある、リアス海岸の半島
coast|半島|1|紀伊半島|きいはんとう|24 29 30|34.3028,135.9550||日本でいちばん大きな半島です。三重県・奈良県・和歌山県にまたがっています。|日本でいちばん大きな半島
coast|岬|3|潮岬|しおのみさき|30|33.4331,135.7625||本州のいちばん南のはしにある岬です。|本州のいちばん南のはしの岬
coast|湾|2|大阪湾|おおさかわん|27 28|34.5000,135.3000||大阪府と兵庫県に面した湾です。うめ立て地が広がり、阪神工業地帯が形づくられています。|うめ立て地が広がり、阪神工業地帯が形づくられた湾
coast|海峡|2|明石海峡|あかしかいきょう|28|34.6150,135.0200||兵庫県の本州と淡路島のあいだの海峡です。明石海峡大橋がかかっています。|本州と淡路島のあいだで、大きなつり橋がかかる海峡
coast|海峡|2|鳴門海峡|なるとかいきょう|28 36|34.2418,134.6513||淡路島と徳島県のあいだの海峡です。大きなうず潮が見られます。|大きなうず潮が見られる海峡
coast|島|1|淡路島|あわじしま|28|34.3833,134.8333||瀬戸内海でいちばん大きな島です。たまねぎの産地として知られます。|瀬戸内海でいちばん大きな島
coast|砂丘|1|鳥取砂丘|とっとりさきゅう|31|35.5425,134.2303||日本海に面した大きな砂丘です。まわりでは、らっきょうなどを育てています。|日本海に面した大きな砂丘
coast|島|2|隠岐諸島|おきしょとう|32|36.2000,133.1667||島根県の日本海にうかぶ島々です。|島根県の日本海にうかぶ島々
coast|海峡|2|関門海峡|かんもんかいきょう|35 40|33.9469,130.9467||本州の山口県と九州の福岡県のあいだの海峡です。橋とトンネルで結ばれています。|本州と九州のあいだにある海峡
coast|島|1|小豆島|しょうどしま|37|34.5136,134.2856||瀬戸内海にうかぶ島です。雨の少ない気候を生かして、オリーブを育てています。|オリーブを育てている、瀬戸内海の島
coast|海岸|2|宇和海|うわかい|38|33.2394,132.2919||愛媛県の西に広がる、入り組んだリアス海岸の海です。真珠やぶりの養殖がさかんです。|真珠やぶりの養殖がさかんな、愛媛県の海
coast|半島|3|佐田岬半島|さだみさきはんとう|38|33.4333,132.2167||愛媛県から九州に向かって細長くつき出た、日本でいちばん細長い半島です。|九州に向かって細長くつき出た半島
coast|岬|2|室戸岬|むろとみさき|39|33.2428,134.1764||高知県の東の太平洋につき出た岬です。台風がよく通ることで知られます。|台風がよく通る、高知県の東の岬
coast|岬|2|足摺岬|あしずりみさき|39|32.7233,133.0200||高知県の西の太平洋につき出た岬です。|高知県の西につき出た岬
coast|湾|2|土佐湾|とさわん|39|33.1667,133.5500||室戸岬と足摺岬のあいだに広がる、大きな湾です。かつおの一本釣りが行われます。|室戸岬と足摺岬のあいだに広がる湾
coast|湾|3|博多湾|はかたわん|40|33.6320,130.3734||福岡市に面した湾です。昔から大陸との行き来の入り口でした。|福岡市に面した湾
coast|海|2|有明海|ありあけかい|40 41 42 43|32.9069,130.3722||九州の4つの県にかこまれた海です。しおが引くと広い干潟があらわれ、のりの養殖がさかんです。|干潟が広く、のりの養殖がさかんな海
coast|島|2|対馬|つしま|42|34.4167,129.3333||九州と朝鮮半島のあいだにある島です。昔から朝鮮半島との行き来の入り口でした。|九州と朝鮮半島のあいだにある島
coast|島|3|五島列島|ごとうれっとう|42|32.6955,128.8408||長崎県の西にならぶ島々です。|長崎県の西にならぶ島々
coast|半島|3|島原半島|しまばらはんとう|42|32.7500,130.2667||長崎県の東につき出た半島で、雲仙岳があります。|雲仙岳がある半島
coast|半島|3|国東半島|くにさきはんとう|44|33.5000,131.6000||大分県の北東につき出た、まるい形の半島です。|大分県の北東につき出た、まるい形の半島
coast|半島|3|大隅半島|おおすみはんとう|46|30.9942,130.6607||鹿児島県の東側の半島です。シラス台地が広がり、畜産がさかんです。|シラス台地が広がり畜産がさかんな、鹿児島県の東側の半島
coast|湾|2|鹿児島湾|かごしまわん|46|31.4697,130.6356||薩摩半島と大隅半島にかこまれた湾で、錦江湾ともよばれます。まん中に桜島があります。|まん中に桜島がある湾
coast|島|1|屋久島|やくしま|46|30.3586,130.5286||樹齢が何千年にもなる屋久すぎの森がある島です。世界自然遺産になっています。|屋久すぎの森があり、世界自然遺産になっている島
coast|島|2|種子島|たねがしま|46|30.5833,130.9833||ロケットを打ち上げる宇宙センターがある島です。戦国時代に鉄砲が伝わりました。|宇宙センターがあり、戦国時代に鉄砲が伝わった島
coast|島|2|奄美大島|あまみおおしま|46|28.3264,129.3744||鹿児島県の南にある島です。アマミノクロウサギなどめずらしい生き物がすみ、世界自然遺産になっています。|アマミノクロウサギがすむ、鹿児島県の南の島
coast|島|1|沖縄島|おきなわじま|47|26.4833,127.9500||沖縄県でいちばん大きな島で、那覇市があります。|沖縄県でいちばん大きな島
coast|島|2|西表島|いりおもてじま|47|24.2925,123.8619||イリオモテヤマネコがすむ島です。マングローブの林が広がり、世界自然遺産になっています。|イリオモテヤマネコがすむ島
coast|島|3|与那国島|よなぐにじま|47|24.4683,123.0047||日本のいちばん西のはしの島です。晴れた日には台湾が見えることがあります。|日本のいちばん西のはしの島
coast|海岸|2|虹の松原|にじのまつばら|41|33.4430,130.0200|唐津市|唐津湾にそって、およそ5kmもクロマツの林が続く海岸です。砂が風で飛ぶのをふせぐために、むかし植えられました。|唐津湾にそって、クロマツの林が長く続く海岸
coast|海|2|鹿島灘|かしまなだ|08|36.1000,140.7000|茨城県の沖|茨城県の太平洋側の沖の海です。岸には、まっすぐな砂浜が長く続きます。|茨城県の太平洋側で、まっすぐな砂浜が続く沖の海
coast|海岸|2|日南海岸|にちなんかいがん|45|31.6000,131.4200|日南市|宮崎県の南の、太平洋ぞいの海岸です。「鬼の洗濯板」とよばれる、波の形のような岩が続きます。|「鬼の洗濯板」とよばれる岩が続く、宮崎県の海岸
coast|港|3|酒田港|さかたこう|06|38.9300,139.8200|酒田市|最上川の河口にある港です。江戸時代には、庄内平野の米を北前船で大阪や江戸へ運びました。|最上川の河口にあり、江戸時代に米を船で運び出した港
coast|砂州|3|天橋立|あまのはしだて|26|35.5700,135.1900|宮津市|宮津湾にある、砂が細長く積もってできた砂州で、松の林が続きます。日本三景の1つです。|砂が細長く積もってできた、松の林が続く日本三景の1つ
coast|海|3|日向灘|ひゅうがなだ|45|32.2000,131.7000|宮崎県の沖|宮崎県の東にある太平洋の海です。沖を暖流の黒潮が流れ、かつおやまぐろの漁が行われます。|宮崎県の東にあり、沖を黒潮が流れる太平洋の海
industry|畑作|1|じゃがいも|じゃがいも|01|43.0000,143.4000|十勝平野|北海道は、じゃがいもがいちばんたくさんとれるところです。すずしい気候が、じゃがいもに合っています。|すずしい北海道でたくさんとれる、カレーにも入るいも
industry|畑作|2|てんさい|てんさい|01|42.8500,143.1000|十勝平野|すずしい北海道で育てる、さとうの原料になる作物です。日本では北海道でしか育てていません。|日本では北海道だけで育てる、さとうの原料になる作物
industry|畑作|1|たまねぎ（北海道）|たまねぎ|01|43.8000,143.9000|北見市周辺|北海道の北見市のまわりでは、たまねぎがたくさんとれます。|北見市のまわりでたくさんとれる野菜
industry|漁港|2|釧路港|くしろこう|01|42.9858,144.3522|釧路市|北海道の東にある漁港です。さんまやいわしなど、たくさんの魚が水あげされます。|北海道の東にあり、さんまなどが水あげされる漁港
industry|畜産|3|パイロットファーム|ぱいろっとふぁーむ|01|43.4300,145.1000|根釧台地|1950年代から、国が根釧台地に大きな実験農場をつくり、酪農を広めました。|国が根釧台地につくった、大きな実験の酪農場
industry|漁港|2|八戸港|はちのへこう|02|40.5486,141.5036|八戸市|青森県の太平洋側にある漁港です。いかやさばがたくさん水あげされます。|青森県の太平洋側にあり、いかやさばが水あげされる漁港
industry|林業|3|青森ひば|あおもりひば|02|41.1000,140.9500|下北半島・津軽半島|青森県の森で育つ木で、天然の三大美林のひとつです。|天然の三大美林のひとつで、青森県の森の木
industry|漁港|2|石巻港|いしのまきこう|04|38.4000,141.3167|石巻市|宮城県の漁港で、たくさんの魚が水あげされます。近くの湾ではカキの養殖もさかんです。|宮城県にあり、カキの養殖も近くでさかんな漁港
industry|果樹|1|りんご（長野）|りんご|20|36.6500,138.3000|長野市周辺|長野県は、青森県の次にりんごがたくさんとれます。|青森県の次にたくさんとれる、長野県のくだもの
industry|畑作|2|かんぴょう|かんぴょう|09|36.4000,139.8500|下野市・壬生町周辺|ゆうがおの実をうすくむいて、かわかしたものです。のり巻きの具になります。ほとんどが栃木県でつくられます。|ゆうがおの実をかわかした、のり巻きの具
industry|畑作|2|こんにゃくいも|こんにゃくいも|10|36.7000,139.0000|下仁田町・昭和村周辺|こんにゃくの原料になるいもです。ほとんどが群馬県で育てられています。|こんにゃくの原料になるいも
industry|漁港|2|焼津港|やいづこう|22|34.8631,138.3262|焼津市|まぐろやかつおが、たくさん水あげされる漁港です。遠くの海まで行く船の基地です。|まぐろやかつおがたくさん水あげされる、静岡県の漁港
industry|水産養殖|1|うなぎ|うなぎ|22|34.7300,137.6000|浜名湖周辺|浜名湖のまわりでは、昔からうなぎの養殖が行われています。|浜名湖のまわりで養殖されてきた魚
industry|林業|3|天竜すぎ|てんりゅうすぎ|22|34.9500,137.8500|天竜川の上流|天竜川の上流の森で育てるすぎで、人工の三大美林のひとつです。|人工の三大美林のひとつで、天竜川の上流で育つすぎ
industry|施設園芸|2|電照菊|でんしょうぎく|23|34.6500,137.2000|渥美半島|温室で夜に電灯をつけて、花がさく時期をおくらせた菊です。ほかの花が少ない時期に出荷できます。|夜に電灯をつけて、花のさく時期をおくらせる菊
industry|野菜|1|キャベツ（愛知）|きゃべつ|23|34.6200,137.1000|渥美半島|あたたかい渥美半島では、冬にキャベツを育てて出荷します。|冬に渥美半島でたくさん育てる野菜
industry|用水|3|愛知用水|あいちようすい|23|35.0000,136.9500|知多半島|木曽川の水を知多半島まで引いた用水です。水の少なかった知多半島で農業ができるようになりました。|木曽川の水を知多半島に引いた用水
industry|用水|3|豊川用水|とよがわようすい|23|34.7000,137.3000|渥美半島|豊川の水を渥美半島まで引いた用水です。温室で花やメロンを育てられるようになりました。|豊川の水を渥美半島に引いた用水
industry|用水|3|明治用水|めいじようすい|23|34.9700,137.1000|岡崎平野|矢作川の水を岡崎平野に引いた用水です。明治時代につくられました。|矢作川の水を岡崎平野に引いた、明治時代の用水
industry|畜産|1|松阪牛|まつさかうし|24|34.5800,136.5300|松阪市周辺|三重県の松阪市のまわりで育てる肉牛です。|三重県の松阪市のまわりで育てる肉牛
industry|林業|3|尾鷲ひのき|おわせひのき|24|34.0700,136.1900|尾鷲市周辺|雨の多い尾鷲市のまわりの森で育てるひのきで、人工の三大美林のひとつです。|人工の三大美林のひとつで、雨の多い三重県の森で育つひのき
industry|野菜|1|水なす|みずなす|27|34.4000,135.3500|泉州地域|大阪府の南の泉州でつくる、水分の多いなすです。つけものにして食べます。|大阪府の南でつくる、水分の多いなす
industry|漁港|2|境港|さかいみなとこう|31|35.5450,133.2350|境港市|鳥取県の日本海側にある漁港です。まぐろやかにが水あげされます。|鳥取県にあり、まぐろやかにが水あげされる漁港
industry|果樹|1|レモン|れもん|34|34.2500,132.9500|瀬戸内海の島々|瀬戸内海の島々は雨が少なくあたたかいので、レモンがたくさんとれます。|瀬戸内海の島々でとれる、すっぱいくだもの
industry|用水|3|香川用水|かがわようすい|37|34.2000,133.8000|讃岐平野|四国山地のむこうの吉野川の水を、トンネルで讃岐平野に引いた用水です。|吉野川の水を讃岐平野に引いた用水
industry|水産養殖|2|ぶりの養殖|ぶりのようしょく|46|31.9500,130.2000|長島町周辺|鹿児島県では、海に大きないけすをつくって、ぶりを育てています。|海のいけすで育てる、成長すると名前がかわる魚
industry|畑作|2|い草|いぐさ|43|32.5000,130.6200|八代平野|たたみの表の材料になる草です。ほとんどが熊本県の八代平野でつくられます。|たたみの表の材料になる草
industry|畜産|1|宮崎牛・地鶏|みやざきぎゅう・じどり|45|32.0000,131.2000|宮崎県中部|宮崎県では牛やにわとりを育てる畜産がさかんです。|宮崎県でさかんに育てる、牛やにわとり
industry|果樹|1|かぼす|かぼす|44|33.0000,131.5000|竹田市・臼杵市周辺|大分県でたくさんとれる、すっぱい実です。料理にしぼってかけます。|大分県でたくさんとれる、料理にしぼる実
industry|野菜|1|ゴーヤー|ごーやー|47|26.3500,127.8000|沖縄島|にがうりともよばれる、あたたかい沖縄の野菜です。|沖縄でよく食べられる、にがい野菜
industry|果樹|1|ぶどう（岡山）|ぶどう|33|34.7500,133.8500|岡山市周辺|岡山県ではマスカットなどのぶどうを、温室でも育てています。|岡山県で温室でも育てるくだもの
industry|畑作|1|にんにく|にんにく|02|40.3300,141.1500|田子町周辺|青森県は、にんにくがいちばんたくさんとれる県です。寒さに強い作物です。|寒い青森県でたくさんとれる、においの強い野菜
industry|漁業|1|あゆ（長良川）|あゆ|21|35.4300,136.7800|岐阜市・長良川|長良川では、鵜という鳥を使ってあゆをとる「鵜飼」が、今も行われています。|長良川で、鵜という鳥を使ってとる魚
industry|果樹|1|梨（千葉）|なし|12|35.7500,139.9500|市川市・白井市周辺|千葉県は、梨がたくさんとれる県です。東京にも近く、新鮮なうちに届けられます。|東京に近い千葉県でたくさんとれるくだもの
industry|稲作|3|早場米|はやばまい|12|35.3500,140.3000|房総半島|あたたかい地域で、ほかよりはやく植えて8月ごろに収穫する米です。台風の前に取り入れられます。|台風の前に、はやく収穫する米
industry|茶|3|うれしの茶|うれしのちゃ|41|33.1000,130.0600|嬉野市|佐賀県の嬉野市のまわりでは、山の斜面で茶を育てています。丸くちぢれた形の茶葉が特ちょうです。|佐賀県の嬉野市で育てる、丸い形の茶葉が特ちょうの飲み物
industry|畑作|2|れんこん|れんこん|08|36.0500,140.3000|霞ヶ浦のまわり|霞ヶ浦のまわりの、低くて水の多い土地で育てています。茨城県は、れんこんの生産が全国一です。|霞ヶ浦のまわりの水の多い土地で育つ、穴のあいた野菜
industry|畑作|2|ほしいも|ほしいも|08|36.4000,140.5400|ひたちなか市|さつまいもを蒸して、切って干した食べ物です。冬の乾いた風が、干すのに向いています。茨城県の生産が全国一です。|さつまいもを蒸して干してつくる、茨城県の特産品
industry|畜産|3|鶏卵|けいらん|08|36.3000,140.3000|茨城県|茨城県は、にわとりの卵の生産が全国でもとても多い県です。大消費地の東京に近く、新鮮なうちに運べます。|東京に近い茨城県で生産が多い、にわとりの卵
industry|畜産|3|那須の酪農|なすのらくのう|09|37.0000,140.0000|那須塩原市|那須の高原では乳牛を育てる酪農がさかんです。栃木県の生乳の生産量は、本州で一番多いです。|本州で一番多い栃木県の生乳を支える、那須の高原の酪農
industry|加工|3|ワイン|わいん|19|35.6600,138.7000|甲州市|山梨県は、とれたぶどうを使ったワインづくりがさかんで、日本ワインの生産量が全国一です。|山梨県で、ぶどうからつくる飲み物（生産量が全国一）
industry|果樹|3|二十世紀梨|にじっせいきなし|31|35.4300,133.8000|湯梨浜町など|鳥取県では、緑の皮の「二十世紀梨」という梨を、むかしから育てています。|鳥取県でむかしから育てている、緑の皮の梨
industry|畑作|3|藍|あい|36|34.0800,134.4500|吉野川の下流|吉野川の下流では、むかし布を青く染める「藍」を育てて、藍染めがさかんになりました。|吉野川の下流で育てられ、布を青く染めるのに使われた植物
industry|林業|3|吉野すぎ|よしのすぎ|29|34.3700,135.8600|吉野町|紀伊山地の雨の多い気候を生かし、まっすぐで質のよい杉を育てる林業がさかんです。|紀伊山地の雨の多い気候で育つ、まっすぐな杉
industry|漁業|3|勝浦のまぐろ|かつうらのまぐろ|30|33.6300,135.9400|那智勝浦町|那智勝浦町の漁港は、生のまぐろが水あげされる量が日本有数です。|和歌山県の那智勝浦町の漁港に、たくさん水あげされる魚
industry|漁業|3|かつおの一本釣り|かつおのいっぽんづり|39|33.2000,133.2000|土佐湾・高知県の港|高知県では、かつおを1匹ずつ釣りざおで釣りあげる「一本釣り」が、むかしから行われています。|高知県でむかしから行われている、かつおを1匹ずつ釣る漁
factory|伝統工芸|2|津軽塗|つがるぬり|02|40.6000,140.4600|弘前市|うるしを何回もぬり重ねて、もようを出す、青森県の漆器です。|青森県の弘前市でつくられる漆器
factory|伝統工芸|2|天童将棋駒|てんどうしょうぎこま|06|38.3600,140.3800|天童市|将棋の駒の多くは、山形県の天童市でつくられています。|山形県の天童市でつくられる、将棋の道具
factory|伝統工芸|2|会津塗|あいづぬり|07|37.4900,139.9300|会津若松市|福島県の会津若松市でつくられる漆器です。|福島県の会津若松市でつくられる漆器
factory|伝統工芸|2|益子焼|ましこやき|09|36.4700,140.0900|益子町|栃木県の益子町でつくられる、あたたかみのある焼き物です。|栃木県の益子町でつくられる焼き物
factory|伝統工芸|2|桐生織|きりゅうおり|10|36.4100,139.3300|桐生市|群馬県の桐生市でつくられる絹の織物です。昔から養蚕がさかんな地域でした。|群馬県の桐生市でつくられる絹の織物
factory|伝統工芸|2|小千谷ちぢみ|おぢやちぢみ|15|37.3100,138.7900|小千谷市|雪の多い新潟県の小千谷市でつくられる麻の織物です。雪の上に布を広げてさらします。|雪の上にさらしてつくる、新潟県の麻の織物
factory|伝統工芸|2|輪島塗|わじまぬり|17|37.3900,136.9000|輪島市|能登半島の輪島市でつくられる、じょうぶで美しい漆器です。|能登半島の輪島市でつくられる漆器
factory|伝統工芸|2|九谷焼|くたにやき|17|36.4000,136.4500|能美市・小松市|赤・青・黄などのあざやかな色で絵をかいた、石川県の焼き物です。|あざやかな色の絵が特徴の、石川県の焼き物
factory|伝統工芸|3|加賀友禅|かがゆうぜん|17|36.5600,136.6500|金沢市|金沢市でつくられる、花や草木の絵をそめた着物の布です。|金沢市でつくられる、絵をそめた着物の布
factory|伝統工芸|2|清水焼|きよみずやき|26|34.9900,135.7800|京都市東山区|京都でつくられる焼き物で、京焼ともよばれます。|京都でつくられる焼き物
factory|伝統工芸|2|備前焼|びぜんやき|33|34.7500,134.1800|備前市|うわぐすりを使わず、土の色をそのまま生かした岡山県の焼き物です。|土の色を生かした、岡山県の焼き物
factory|伝統工芸|3|熊野筆|くまのふで|34|34.3400,132.5800|熊野町|広島県の熊野町でつくられる筆です。書道の筆や化粧の筆に使われます。|広島県の熊野町でつくられる筆
factory|伝統工芸|3|丸亀うちわ|まるがめうちわ|37|34.2900,133.8000|丸亀市|香川県の丸亀市でつくられる竹のうちわです。|香川県の丸亀市でつくられる、竹のうちわ
factory|伝統工芸|2|博多織|はかたおり|40|33.5900,130.4100|福岡市|福岡市の博多でつくられる、じょうぶな絹の織物です。|福岡市の博多でつくられる織物
factory|伝統工芸|3|大島紬|おおしまつむぎ|46|28.3800,129.4900|奄美大島|奄美大島でつくられる絹の織物です。泥でそめるのが特徴です。|泥でそめてつくる、奄美大島の織物
factory|伝統工芸|3|琉球びんがた|りゅうきゅうびんがた|47|26.2100,127.6900|那覇市|あざやかな色で花や鳥をそめた、沖縄の布です。|あざやかな色でそめた、沖縄の布
factory|工業都市|2|富士市の製紙|ふじしのせいし|22|35.1600,138.6800|富士市|富士山の豊かな地下水を使って、紙をつくる工場が集まっています。|富士山の地下水を使って紙をつくる工場が集まる市
factory|工業都市|2|野田のしょうゆ|のだのしょうゆ|12|35.9500,139.8700|野田市|千葉県の野田市は、昔からしょうゆづくりで知られます。利根川や江戸川の舟で原料や製品を運びました。|千葉県の野田市でつくられてきた調味料
factory|工業都市|3|室蘭の製鉄|むろらんのせいてつ|01|42.3200,140.9700|室蘭市|北海道の室蘭市には大きな製鉄所があり、鉄の町として発展しました。|北海道で製鉄所があり、鉄の町として発展した市
factory|工業都市|2|日立の電気機械|ひたちのでんききかい|08|36.6000,140.6500|日立市|茨城県の日立市は、電気の機械をつくる会社が生まれた町です。|電気の機械をつくる会社が生まれた、茨城県の市
factory|工業地帯|3|京浜工業地帯|けいひんこうぎょうちたい|13|35.5500,139.7800|東京湾岸|東京都と神奈川県の東京湾ぞいに広がる工業地帯です。印刷や機械などさまざまな工業が集まっています。|東京都と神奈川県の東京湾ぞいに広がる工業地帯
factory|工業地帯|3|中京工業地帯|ちゅうきょうこうぎょうちたい|23 24|35.0500,136.8500|名古屋市・伊勢湾岸|愛知県を中心に広がる、工業製品の出荷額が日本一の工業地帯です。自動車工業が特にさかんです。|工業製品の出荷額が日本一で、自動車工業がさかんな工業地帯
factory|工業地帯|3|阪神工業地帯|はんしんこうぎょうちたい|28|34.6800,135.2500|神戸市・尼崎市|大阪府と兵庫県の大阪湾ぞいに広がる工業地帯です。中小の工場が多いのが特徴です。|大阪府と兵庫県に広がり、中小の工場が多い工業地帯
factory|工業地域|3|関東内陸工業地域|かんとうないりくこうぎょうちいき|09 10 11|36.3000,139.4000|群馬県・栃木県・埼玉県|高速道路の近くに、自動車や電気機械の工場が集まった工業地域です。|海から離れた関東の内陸で、高速道路の近くに工場が集まる工業地域
factory|工業地域|3|東海工業地域|とうかいこうぎょういき|22|34.8500,138.1000|静岡県の太平洋側|静岡県の太平洋ぞいに広がる工業地域です。浜松市の楽器やオートバイ、富士市の紙などがつくられます。|静岡県の太平洋ぞいに広がる工業地域
factory|工業地域|3|北陸工業地域|ほくりくこうぎょうちいき|15 16 17 18|36.9000,137.2000|北陸地方の日本海側|新潟県から福井県の日本海ぞいに広がる工業地域です。伝統工業や、雪どけ水の電気を使う工業が発達しました。|北陸の日本海ぞいに広がり、伝統工業が発達した工業地域
factory|工業地域|3|瀬戸内工業地域|せとうちこうぎょうちいき|33 34 35 37 38|34.4000,133.0000|瀬戸内海の沿岸|瀬戸内海ぞいに広がる工業地域です。塩田の跡地などに石油化学コンビナートや製鉄所がつくられました。|瀬戸内海ぞいの塩田の跡地などに工場がつくられた工業地域
factory|IC|3|シリコンアイランド|しりこんあいらんど|43 44|32.8500,130.8000|熊本県・大分県|九州には、IC（集積回路）をつくる工場が多く、「シリコンアイランド」とよばれます。ICは小さくて軽いので飛行機でも運べます。|ICの工場が多い九州のよび名
factory|エネルギー|2|地熱発電（八丁原）|ちねつはつでん|44|33.1000,131.1900|九重町|火山の地下の熱い水蒸気を使って電気をつくります。大分県には日本最大級の地熱発電所があります。|火山の地下の熱い水蒸気を使う発電
factory|公害|3|水俣病|みなまたびょう|43|32.2100,130.4000|水俣市|工場が海に流した有機水銀が原因で、多くの人が苦しんだ公害病です。二度とおこさないための取り組みが続いています。|熊本県の水俣市で発生した、有機水銀による公害病
factory|公害|3|新潟水俣病|にいがたみなまたびょう|15|37.8500,139.2000|阿賀野川の下流|阿賀野川の上流の工場から流れた有機水銀が原因の公害病です。|阿賀野川の下流で発生した、有機水銀による公害病
factory|公害|3|イタイイタイ病|いたいいたいびょう|16|36.6000,137.2500|神通川の下流|神通川の上流の鉱山から流れたカドミウムが原因の公害病です。|神通川の下流で発生した、カドミウムによる公害病
factory|公害|3|四日市ぜんそく|よっかいちぜんそく|24|34.9600,136.6300|四日市市|石油化学コンビナートのけむりにふくまれた亜硫酸ガスで、多くの人がぜんそくに苦しんだ公害病です。|コンビナートのけむりが原因となった公害病
factory|伝統工芸|2|江戸切子|えどきりこ|13|35.6900,139.8200|江東区・墨田区|ガラスの表面に、細かいもようをけずって入れる、東京の伝統的工芸品です。|ガラスの表面に、もようをけずって入れる東京の伝統的工芸品
factory|伝統工芸|2|岩槻人形|いわつきにんぎょう|11|35.9500,139.7000|さいたま市岩槻区|さいたま市の岩槻では、ひな人形などの人形づくりが、むかしからさかんです。|さいたま市の岩槻で、むかしからつくられている人形
factory|エネルギー|3|若狭湾の原子力発電所|わかさわんのげんしりょくはつでんしょ|18|35.7000,135.9700|敦賀市・美浜町・高浜町など|若狭湾ぞいには原子力発電所が多く集まっていて、つくった電気は関西地方などへ送られています。|若狭湾ぞいに多く集まる発電所
factory|伝統工芸|3|関の刃物|せきのはもの|21|35.4900,136.9200|関市|関市では、むかしの刀づくりの技術を生かして、包丁などの刃物をつくっています。|岐阜県の関市で、刀づくりの技術を生かしてつくる製品
factory|伝統工芸|3|信楽焼|しがらきやき|25|34.8800,136.0700|甲賀市信楽|信楽では、ねん土を焼いて、たぬきの置物や食器などをつくる焼き物がさかんです。|滋賀県の信楽でつくる、たぬきの置物で知られる焼き物
factory|中小工場|3|東大阪の町工場|ひがしおおさかのまちこうば|27|34.6800,135.6000|東大阪市|東大阪市には小さな町工場がたくさんあり、ねじや部品など、高い技術がいる製品をつくっています。|小さな町工場がたくさん集まる、大阪府の市
transport|新幹線|1|東海道新幹線|とうかいどうしんかんせん|13 14 22 23 21 25 26 27|35.6811,139.7667;35.6282,139.7387;35.5068,139.6169;35.2558,139.1556;35.1036,139.0774;35.1263,138.9112;34.9716,138.3886;34.7034,137.7344;34.7628,137.3817;35.1707,136.8816;35.3158,136.6856;35.3147,136.2900;34.9855,135.7578;34.7335,135.5001||東京駅と新大阪駅を結ぶ新幹線です。1964年の東京オリンピックに合わせて開通した、日本で最初の新幹線です。|1964年に開通した、日本で最初の新幹線
transport|新幹線|1|山陽新幹線|さんようしんかんせん|27 28 33 34 35 40|34.7335,135.5001;34.7067,135.1962;34.6669,134.9605;34.8267,134.6909;34.6664,133.9186;34.4892,133.3616;34.3978,132.4755;34.0931,131.3972;34.0057,130.9488;33.8867,130.8827;33.5900,130.4206||新大阪駅と博多駅を結ぶ新幹線です。関門海峡の下をトンネルで通って九州へ行きます。|新大阪駅と博多駅を結ぶ新幹線
transport|新幹線|1|九州新幹線|きゅうしゅうしんかんせん|40 41 43 46|33.5900,130.4206;33.3702,130.4912;33.3204,130.5013;32.7900,130.6889;32.5178,130.6349;32.0896,130.3584;31.8137,130.3124;31.5837,130.5417||博多駅と鹿児島中央駅を結ぶ新幹線です。|博多駅と鹿児島中央駅を結ぶ新幹線
transport|新幹線|2|西九州新幹線|にしきゅうしゅうしんかんせん|41 42|33.1963,130.0229;33.1066,129.9990;32.9328,129.9569;32.8518,130.0415;32.7527,129.8691||佐賀県の武雄温泉駅と長崎駅を結ぶ新幹線です。2022年に開通しました。|武雄温泉駅と長崎駅を結ぶ、2022年に開通した新幹線
transport|新幹線|1|東北新幹線|とうほくしんかんせん|13 11 09 07 04 03 02|35.6811,139.7667;35.9063,139.6238;36.5586,139.8983;36.9318,140.0206;37.3978,140.3883;37.7541,140.4603;38.2603,140.8822;38.9261,141.1392;39.7017,141.1364;40.5094,141.4308;40.8275,140.6935||東京駅と新青森駅を結ぶ新幹線です。東北地方を南北に走ります。|東京駅と新青森駅を結ぶ新幹線
transport|新幹線|1|北海道新幹線|ほっかいどうしんかんせん|02 01|40.8275,140.6935;41.1451,140.5155;41.6777,140.4341;41.9047,140.6484||新青森駅と新函館北斗駅を結ぶ新幹線です。海の下の青函トンネルを通ります。|青函トンネルを通って北海道へ行く新幹線
transport|新幹線|1|上越新幹線|じょうえつしんかんせん|11 10 15|35.9063,139.6238;36.3225,139.0128;36.6932,138.9776;36.9359,138.8096;37.4473,138.8542;37.6490,138.9394;37.9120,139.0619||大宮駅と新潟駅を結ぶ新幹線です。越後山脈を長いトンネルでぬけます。|大宮駅と新潟駅を結ぶ新幹線
transport|新幹線|1|北陸新幹線|ほくりくしんかんせん|10 20 15 16 17 18|36.3225,139.0128;36.3426,138.6352;36.6431,138.1887;37.0813,138.2485;37.0436,137.8613;36.7012,137.2132;36.7269,137.0114;36.5783,136.6478;36.4019,136.4527;36.0621,136.2233;35.6451,136.0781||高崎駅から長野駅・金沢駅を通って、福井県の敦賀駅まで行く新幹線です。2024年に敦賀駅までのびました。|長野・金沢を通り、2024年に敦賀駅までのびた新幹線
transport|新幹線|2|山形新幹線|やまがたしんかんせん|07 06|37.7541,140.4603;37.9096,140.1282;38.2487,140.3275;38.4286,140.3809;38.7627,140.3061||福島駅から山形駅・新庄駅へ行く新幹線です。ふつうの線路を走る「ミニ新幹線」です。|福島駅から新庄駅へ行く「ミニ新幹線」
transport|新幹線|2|秋田新幹線|あきたしんかんせん|03 05|39.7017,141.1364;39.6894,140.9749;39.7003,140.7224;39.5917,140.5710;39.4654,140.4796;39.7168,140.1297||盛岡駅と秋田駅を結ぶ「ミニ新幹線」です。|盛岡駅と秋田駅を結ぶ「ミニ新幹線」
transport|空港|1|新千歳空港|しんちとせくうこう|01|42.7750,141.6922||北海道でいちばん大きな空港です。東京と札幌を結ぶ便は、とても多くの人が利用します。|北海道でいちばん大きな空港
transport|空港|1|羽田空港|はねだくうこう|13|35.5533,139.7811||東京湾にある、日本でいちばん多くの人が利用する空港です。正式には東京国際空港といいます。|東京湾にある、日本でいちばん利用者が多い空港
transport|空港|1|成田国際空港|なりたこくさいくうこう|12|35.7649,140.3885||千葉県にある国際空港です。IC（集積回路）など、軽くて高いものを飛行機で輸出入しています。|千葉県にあり、ICなどを輸出入する国際空港
transport|空港|1|中部国際空港|ちゅうぶこくさいくうこう|23|34.8583,136.8053||伊勢湾の海の上につくられた空港で、「セントレア」とよばれます。2005年に開港しました。|伊勢湾の海の上につくられた「セントレア」
transport|空港|1|関西国際空港|かんさいこくさいくうこう|27|34.4342,135.2328||大阪湾の海の上の人工島につくられた空港です。24時間使えます。|大阪湾の人工島につくられた空港
transport|空港|1|福岡空港|ふくおかくうこう|40|33.5844,130.4517||町の中心から近く、地下鉄ですぐ行ける空港です。|町の中心から地下鉄ですぐ行ける、九州の空港
transport|空港|1|那覇空港|なはくうこう|47|26.1933,127.6397||沖縄県の空の玄関です。たくさんの観光客が利用します。|沖縄県の空の玄関の空港
transport|トンネル|2|青函トンネル|せいかんとんねる|01 02|41.3000,140.3500||津軽海峡の海の下を通って、北海道と本州を結ぶ鉄道のトンネルです。|津軽海峡の下で北海道と本州を結ぶトンネル
transport|橋|2|関門橋|かんもんきょう|35 40|33.9619,130.9584||関門海峡にかかり、本州と九州を結ぶ高速道路の橋です。海の下には鉄道や道路のトンネルもあります。|関門海峡にかかり、本州と九州を結ぶ橋
transport|橋|1|明石海峡大橋|あかしかいきょうおおはし|28|34.6164,135.0203||神戸市と淡路島を結ぶ、世界でも最大級の長さのつり橋です。神戸・鳴門ルートの一部です。|神戸市と淡路島を結ぶ、世界最大級のつり橋
transport|橋|2|瀬戸大橋|せとおおはし|33 37|34.3983,133.8100||岡山県と香川県を結ぶ橋です。上を自動車、下を鉄道が通る2階建ての橋です。|上を自動車、下を鉄道が通る、本州と四国を結ぶ橋
transport|橋|2|瀬戸内しまなみ海道|せとうちしまなみかいどう|34 38|34.2000,133.0500||広島県の尾道市と愛媛県の今治市を、島々をわたる橋で結ぶ道路です。自転車でもわたれます。|尾道市と今治市を島々の橋で結ぶ道路
transport|橋|2|大鳴門橋|おおなるときょう|28 36|34.2392,134.6519||淡路島と徳島県を結ぶ橋で、下にうず潮が見えます。|淡路島と徳島県を結び、下にうず潮が見える橋
transport|道路|2|東京湾アクアライン|とうきょうわんあくあらいん|12 14|35.4700,139.8700||神奈川県の川崎市と千葉県の木更津市を、海の下のトンネルと橋で結ぶ道路です。|川崎市と木更津市を海の下のトンネルと橋で結ぶ道路
transport|道路|3|東名高速道路|とうめいこうそくどうろ|13 14 22 23|35.6274,139.6258;35.4237,139.3631;35.2961,138.9508;34.9472,138.3938;34.7477,137.7886;35.0212,137.1476;35.3031,136.9072||東京と愛知県を結ぶ高速道路です。トラックで多くの荷物が運ばれます。|東京と愛知県を結ぶ高速道路
transport|港|3|名古屋港|なごやこう|23|35.0300,136.8500||伊勢湾にある、日本を代表する貿易港です。自動車がたくさん輸出されます。|自動車がたくさん輸出される、伊勢湾の港
transport|港|3|横浜港|よこはまこう|14|35.4500,139.6461||東京湾にある、日本を代表する貿易港です。幕末に外国との貿易のために開かれました。|幕末に開かれた、東京湾の貿易港
transport|港|3|神戸港|こうべこう|28|34.6775,135.2269||大阪湾にある貿易港です。ポートアイランドなどの人工島がつくられました。|ポートアイランドなどの人工島がある貿易港
nature|国立公園|2|知床国立公園|しれとここくりつこうえん|01|44.1619,145.2356||知床半島の自然を守る国立公園です。ヒグマやワシがくらし、世界自然遺産になっています。|ヒグマがくらし、世界自然遺産になっている北海道の国立公園
nature|国立公園|2|釧路湿原国立公園|くしろしつげんこくりつこうえん|01|43.1080,144.4010||日本でいちばん大きな湿原を守る国立公園です。タンチョウがくらしています。|日本でいちばん大きな湿原を守る国立公園
nature|国立公園|3|大雪山国立公園|だいせつざんこくりつこうえん|01|43.6603,142.8581||北海道のまん中にある、日本でいちばん広い国立公園です。|北海道のまん中にある、日本でいちばん広い国立公園
nature|国立公園|3|支笏洞爺国立公園|しこつとうやこくりつこうえん|01|42.6667,141.0000||支笏湖や洞爺湖、羊蹄山など、火山がつくった景色が広がる国立公園です。|火山がつくった湖が多い、北海道の国立公園
nature|国立公園|3|十和田八幡平国立公園|とわだはちまんたいこくりつこうえん|02 03 05|40.3000,140.8000||十和田湖や八幡平など、青森県・岩手県・秋田県にまたがる国立公園です。|十和田湖があり、青森県・岩手県・秋田県にまたがる国立公園
nature|国立公園|3|三陸復興国立公園|さんりくふっこうこくりつこうえん|02 03 04|39.0719,141.7169||三陸海岸の自然を守る国立公園です。東日本大震災のあと、復興の願いをこめて名前がつけられました。|三陸海岸の自然を守り、復興の願いがこめられた国立公園
nature|国立公園|2|日光国立公園|にっこうこくりつこうえん|07 09 10|36.9786,139.3950||中禅寺湖や華厳の滝などの自然と、日光東照宮などの文化財がある国立公園です。|中禅寺湖や華厳の滝がある国立公園
nature|国立公園|2|尾瀬国立公園|おぜこくりつこうえん|07 09 10 15|36.9272,139.3161||湿原に木道がのび、ミズバショウの花で知られる国立公園です。|湿原の木道とミズバショウで知られる国立公園
nature|国立公園|2|富士箱根伊豆国立公園|ふじはこねいずこくりつこうえん|13 14 19 22|34.6667,139.0000||富士山や箱根、伊豆半島や伊豆諸島をふくむ国立公園です。|富士山や箱根、伊豆半島をふくむ国立公園
nature|国立公園|3|小笠原国立公園|おがさわらこくりつこうえん|13|26.8667,142.1830||小笠原諸島の自然を守る国立公園です。島にしかいない生き物が多くいます。|小笠原諸島の自然を守る国立公園
nature|国立公園|2|中部山岳国立公園|ちゅうぶさんがくこくりつこうえん|15 16 20 21|36.7583,137.7917||北アルプスの山々をふくむ国立公園で、上高地や立山があります。|上高地や立山がある、北アルプスの国立公園
nature|国立公園|2|白山国立公園|はくさんこくりつこうえん|16 17 18 21|36.1550,136.7881||石川県・岐阜県などにまたがる白山を中心とした国立公園です。|白山を中心とした国立公園
nature|国立公園|3|伊勢志摩国立公園|いせしまこくりつこうえん|24|34.4550,136.7258||伊勢神宮や、英虞湾のリアス海岸をふくむ国立公園です。|伊勢神宮や英虞湾をふくむ国立公園
nature|国立公園|2|吉野熊野国立公園|よしのくまのこくりつこうえん|24 29 30|34.0000,136.0000||紀伊半島の山や海岸の自然を守る国立公園です。吉野山の桜や熊野古道があります。|吉野山の桜や熊野古道がある、紀伊半島の国立公園
nature|国立公園|2|瀬戸内海国立公園|せとないかいこくりつこうえん|27 28 30 33 34 35 36 37 38 40 44|34.1700,133.3300||瀬戸内海の島々の景色を守る、日本で最初に指定された国立公園のひとつです。|瀬戸内海の島々を守る、日本で最初の国立公園のひとつ
nature|国立公園|2|大山隠岐国立公園|だいせんおきこくりつこうえん|31 32 33|35.4500,133.7700||大山や隠岐諸島、出雲大社のまわりをふくむ国立公園です。|大山や隠岐諸島をふくむ国立公園
nature|国立公園|2|足摺宇和海国立公園|あしずりうわかいこくりつこうえん|38 39|32.7239,133.0200||足摺岬や宇和海の海岸を守る国立公園です。|足摺岬や宇和海の海岸を守る国立公園
nature|国立公園|2|阿蘇くじゅう国立公園|あそくじゅうこくりつこうえん|43 44|32.8850,131.1042||世界最大級のカルデラをもつ阿蘇山と、くじゅう連山をふくむ国立公園です。|世界最大級のカルデラをもつ阿蘇山がある国立公園
nature|国立公園|3|雲仙天草国立公園|うんぜんあまくさこくりつこうえん|42 43 46|32.8000,130.3000||雲仙岳と天草の島々をふくむ国立公園です。日本で最初に指定された国立公園のひとつです。|雲仙岳と天草の島々をふくむ国立公園
nature|国立公園|2|霧島錦江湾国立公園|きりしまきんこうわんこくりつこうえん|45 46|31.3000,130.7000||霧島山や桜島、鹿児島湾（錦江湾）をふくむ、火山の多い国立公園です。|霧島山や桜島をふくむ、火山の多い国立公園
nature|国立公園|2|屋久島国立公園|やくしまこくりつこうえん|46|30.3373,130.5038||屋久すぎの森を守る国立公園で、世界自然遺産になっています。|屋久すぎの森を守る国立公園
nature|国立公園|3|奄美群島国立公園|あまみぐんとうこくりつこうえん|46|27.7800,128.9200||奄美大島などの島々の森と海を守る国立公園です。|奄美大島などの島々の森と海を守る国立公園
nature|国立公園|3|やんばる国立公園|やんばるこくりつこうえん|47|26.7167,128.2167||沖縄島の北の森を守る国立公園です。ヤンバルクイナがくらしています。|ヤンバルクイナがくらす、沖縄島の北の国立公園
nature|国立公園|2|西表石垣国立公園|いりおもていしがきこくりつこうえん|47|24.3200,123.8800||西表島や石垣島のさんご礁とマングローブの林を守る国立公園です。|西表島や石垣島のさんご礁を守る国立公園
nature|国立公園|3|磐梯朝日国立公園|ばんだいあさひこくりつこうえん|06 07 15|38.3000,139.9500|山形県・福島県・新潟県|山形・福島・新潟の3県にまたがる国立公園です。出羽三山、朝日連峰、磐梯山と猪苗代湖などがふくまれます。|出羽三山や磐梯山をふくむ、3つの県にまたがる国立公園
nature|国立公園|3|上信越高原国立公園|じょうしんえつこうげんこくりつこうえん|10 15 20|36.7500,138.5500|群馬県・新潟県・長野県|群馬・新潟・長野の3県にまたがる国立公園です。谷川岳や浅間山、志賀高原などがふくまれます。|谷川岳や浅間山、志賀高原をふくむ国立公園
nature|国立公園|3|山陰海岸国立公園|さんいんかいがんこくりつこうえん|26 28 31|35.6000,134.6000|京都府・兵庫県・鳥取県|京都府・兵庫県・鳥取県の日本海ぞいに続く国立公園です。鳥取砂丘もふくまれます。|日本海ぞいに続き、鳥取砂丘もふくむ国立公園
nature|国立公園|3|南アルプス国立公園|みなみあるぷすこくりつこうえん|19 20 22|35.6700,138.2400|山梨県・長野県・静岡県|赤石山脈の山々をふくむ国立公園です。日本で2番目に高い北岳があります。|赤石山脈の山々と、日本で2番目に高い北岳をふくむ国立公園
nature|国立公園|3|秩父多摩甲斐国立公園|ちちぶたまかいこくりつこうえん|11 13 19 20|35.9000,138.9000|埼玉県・東京都・山梨県・長野県|埼玉・東京・山梨・長野にまたがる、山と森の国立公園です。荒川や多摩川の上流の森が広がります。|荒川や多摩川の上流の森が広がる、4つの都県にまたがる国立公園
"""

# 既存の産業カードの級とタブ。pid|名前|級|タブ
EXISTING_LEVEL_ROWS = """
01|十勝平野の畑作|1|industry
01|根釧台地の酪農|1|industry
01|石狩平野の米|1|industry
01|ホタテガイ|1|industry
02|りんご|1|industry
02|ホタテガイ養殖|2|industry
03|わかめ養殖|1|industry
03|南部鉄器|2|factory
04|大崎平野の米|1|industry
04|カキ養殖|2|industry
05|秋田平野の米|1|industry
05|秋田杉|2|industry
06|さくらんぼ|1|industry
06|庄内平野の米|1|industry
07|桃|1|industry
07|会津盆地の米|1|industry
08|メロン|1|industry
08|鹿島臨海工業地域|3|factory
08|水戸の納豆|1|industry
09|いちご|1|industry
09|自動車工業|2|factory
10|キャベツ|1|industry
10|自動車工業|2|factory
11|ねぎ|1|industry
11|内陸の自動車工業|3|factory
11|狭山茶|2|industry
12|落花生（ピーナッツ）|1|industry
12|京葉工業地域|3|factory
12|銚子の漁業|2|industry
13|印刷・出版|3|factory
13|小松菜|1|industry
13|金融・商業|3|industry
14|京浜工業地帯|3|factory
14|だいこん|1|industry
15|越後平野の米|1|industry
15|燕三条の金属加工|2|factory
16|砺波平野の米|1|industry
16|医薬品工業|3|factory
17|金沢箔|2|factory
17|加賀平野の米|1|industry
18|めがね枠|2|factory
18|越前がに|1|industry
19|ぶどう|1|industry
19|桃|1|industry
20|レタス|1|industry
20|精密機械工業|2|factory
21|美濃焼|2|factory
21|飛騨の木工|2|factory
22|茶|1|industry
22|楽器・オートバイ|2|factory
23|中京の自動車工業|2|factory
23|瀬戸焼|2|factory
24|真珠養殖|2|industry
24|石油化学コンビナート|3|factory
25|近江米|1|industry
25|琵琶湖の漁業|2|industry
25|ふなずし|2|industry
26|宇治茶|1|industry
26|西陣織|2|factory
27|阪神工業地帯|3|factory
27|町工場の部品づくり|2|factory
28|造船業|3|factory
28|たまねぎ|1|industry
29|吉野の林業|3|industry
29|柿|1|industry
29|なし|1|industry
30|みかん|1|industry
30|梅|1|industry
31|なし|1|industry
31|らっきょう|2|industry
32|ヤマトシジミ|1|industry
32|出雲平野の米|1|industry
33|水島の臨海工業|3|factory
33|白桃|1|industry
34|自動車工業|2|factory
34|カキ養殖|1|industry
35|周南の石油化学|3|factory
35|ふぐ|1|industry
36|すだち|1|industry
36|鳴門わかめ|1|industry
37|ため池を使う稲作|2|industry
37|讃岐うどん|1|industry
37|オリーブ|1|industry
38|みかん|1|industry
38|今治の造船|3|factory
38|真珠養殖|2|industry
39|なすの促成栽培|1|industry
39|カツオ漁|1|industry
40|北九州の鉄鋼業|3|factory
40|いちご|1|industry
41|のり養殖|1|industry
41|伊万里・有田焼|2|factory
42|びわ|1|industry
42|造船業|3|factory
43|肉牛の放牧|1|industry
43|トマト|1|industry
44|原木しいたけ|1|industry
44|臨海部の鉄鋼業|3|factory
45|ピーマンの促成栽培|1|industry
45|ブロイラーの飼育|1|industry
46|さつまいも|1|industry
46|養豚|1|industry
46|茶|1|industry
47|さとうきび|1|industry
47|観光業|2|industry
47|パイナップル|1|industry
"""

# 追加した内容の写真（Wikimedia Commons）。名前|ファイル名|説明|クレジット
LEVEL_PHOTO_ROWS = """
知床半島|Shiretoko_Peninsula_Hokkaido_Japan_SRTM.jpg|知床半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
内浦湾|Bay_of_Uchiura-Wan_NASA-SRTM_PIA02751_md.jpg|内浦湾のあたりの地形（立体図）|画像：NASA/JPL/NIMA／パブリックドメイン（Wikimedia Commons）
利尻島|Rishiriislandairplane.jpg|利尻島|写真：Wikicommonsjoker／CC BY-SA 3.0（Wikimedia Commons）
択捉島|Iturup_Terra_cut.jpg|宇宙から見た択捉島|画像：MODIS Rapid Response Project at NASA/GSF／パブリックドメイン（Wikimedia Commons）
国後島|Kunashir.jpg|宇宙から見た国後島|画像：NASA／パブリックドメイン（Wikimedia Commons）
下北半島|Shimokita_Peninsula_Aomori_Japan_SRTM.jpg|下北半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
津軽半島|TsugaruPeninsulaJpLandsat.jpg|宇宙から見た津軽半島|画像：Global Land Cover Facility／CC BY-SA 3.0（Wikimedia Commons）
三陸海岸|Goisi-kaigan.jpg|三陸海岸の碁石海岸|写真：Junpei Satoh／CC BY-SA 3.0（Wikimedia Commons）
松島湾|Matsushima_miyagi_z.JPG|松島湾|写真：Chensiyuan／CC BY-SA 4.0（Wikimedia Commons）
仙台湾|The_topography_surrounding_Sendai.jpg|仙台湾のあたりの地形（立体図）|画像：NASA/JPL/NGA／パブリックドメイン（Wikimedia Commons）
男鹿半島|Oga_Peninsula_and_Hachirogata_Akita_Japan_SRTM.jpg|男鹿半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
九十九里浜|Kujukuri_beach(九十九里浜),_Chiba(Japan)_from_Airplane(航空写真)_-_panoramio.jpg|空から見た九十九里浜|写真：PSnyan／CC BY-SA 3.0（Wikimedia Commons）
房総半島|Bōsō_Peninsula_by_Sentinel-2,_2018-10-30.jpg|宇宙から見た房総半島|画像：Copernicus Sentinel-2, ESA／CC BY-SA 3.0 igo（Wikimedia Commons）
犬吠埼|犬吠埼灯台_(Inubozaki_Lighthouse)_07_Aug,_2009_-_panoramio.jpg|犬吠埼|写真：Hiroaki Kaneko／CC BY-SA 3.0（Wikimedia Commons）
東京湾|Tokyo_L7_lrg.jpg|宇宙から見た東京湾|画像：USGS／パブリックドメイン（Wikimedia Commons）
伊豆大島|Landsat_IzuOshima_Island.jpg|宇宙から見た伊豆大島|画像：Global Land Cover Facility／CC BY-SA 3.0（Wikimedia Commons）
沖ノ鳥島|Okinotorishima20070602.jpg|空から見た沖ノ鳥島|写真：国土交通省関東地方整備局京浜河川事務所／CC BY 4.0（Wikimedia Commons）
南鳥島|Aerial-View-Minamitori-Island-1987.jpg|空から見た南鳥島|写真：Chief Master Sergeant Don Sutherland, U.／パブリックドメイン（Wikimedia Commons）
三浦半島|Miura_Peninsula_Kanagawa_Japan_SRTM.jpg|三浦半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
相模湾|相模湾.jpg|相模湾|写真：Zushi-Wiki／CC BY-SA 4.0（Wikimedia Commons）
佐渡島|SadoGaShima.jpg|佐渡島|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
富山湾|The_aerial_photograph_of_Toyama_-_flickr(3).jpg|空から見た富山湾|写真：極地狐／CC BY-SA 2.0（Wikimedia Commons）
能登半島|Noto_Peninsula_Ishikawa_Japan_SRTM.jpg|能登半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
若狭湾|Aoto_no_oohashi.jpg|若狭湾の海と橋|写真：藤谷良秀／CC BY-SA 3.0（Wikimedia Commons）
伊豆半島|Izu_Peninsula_Shizuoka_Japan_SRTM.jpg|伊豆半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
駿河湾|Mount_Fuji_and_Ashitaka_Mountains_from_Satta_Pass.JPG|駿河湾ごしの富士山|写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）
渥美半島|Mikawa_Bay_Aichi_Japan_SRTM.jpg|渥美半島と三河湾のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
知多半島|Mikawa_Bay_Aichi_Japan_SRTM.jpg|知多半島と三河湾のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
伊勢湾|Ise_bay.png|宇宙から見た伊勢湾|画像：NASA／パブリックドメイン（Wikimedia Commons）
三河湾|Mikawa_Bay_Aichi_Japan_SRTM.jpg|三河湾のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
志摩半島|Shima_Peninsula_Relief_Map,_SRTM-1.jpg|志摩半島のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
潮岬|潮岬南端部_(クレ崎).jpg|潮岬の南のはし|写真：ほっきー／CC BY-SA 4.0（Wikimedia Commons）
大阪湾|Osaka-Bay_1.png|宇宙から見た大阪湾|画像：Pinqui／パブリックドメイン（Wikimedia Commons）
淡路島|Awaji-island_1.png|宇宙から見た淡路島|画像：Pinqui／パブリックドメイン（Wikimedia Commons）
鳥取砂丘|Tottori-Sakyu_Tottori_Japan.JPG|鳥取砂丘|写真：Hashi photo／CC BY-SA 3.0（Wikimedia Commons）
隠岐諸島|20090923隠岐諸島.jpg|空から見た隠岐諸島|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
小豆島|Syodoshima_landsat.jpg|宇宙から見た小豆島|画像：Tdk／CC BY-SA 3.0（Wikimedia Commons）
宇和海|Uwa_Sea_Pearl_Farm.JPG|宇和海の真珠の養殖|写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）
佐田岬半島|Sadamisaki01.jpg|佐田岬の海峡|写真：Dokudami／CC BY-SA 4.0（Wikimedia Commons）
室戸岬|Murotomisaki20220510_4.jpg|室戸岬|写真：Dokudami／CC BY-SA 4.0（Wikimedia Commons）
足摺岬|Tosashimizu_Ashizuri_Cape_1.jpg|足摺岬|写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）
土佐湾|Zenjibuji_06.JPG|土佐湾のながめ|写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）
博多湾|View_of_Hakata_Bay_and_Fukuoka_City_from_Nokonoshima_Island_20140506.JPG|能古島から見た博多湾と福岡市|写真：そらみみ／CC BY-SA 3.0（Wikimedia Commons）
有明海|Aqua_2007-09-18_0440UTC.jpg|宇宙から見た有明海|画像：Pekachu (talk)／パブリックドメイン（Wikimedia Commons）
島原半島|Shimabara_Peninsula_Japan_SRTM.jpg|島原半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
国東半島|Beppu_Gulf.jpg|宇宙から見た別府湾と国東半島|画像：Jacques Descloitres, MODIS Land Rapid Re／パブリックドメイン（Wikimedia Commons）
鹿児島湾|Osumi_Peninsula_Kagoshima_Japan_SRTM.jpg|鹿児島湾のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
屋久島|Yakushima.jpg|宇宙から見た屋久島|画像：NASA／パブリックドメイン（Wikimedia Commons）
奄美大島|Amami_Oshima_ISS019.jpg|宇宙から見た奄美大島|画像：Image Science and Analysis Laboratory, N／パブリックドメイン（Wikimedia Commons）
沖縄島|Okinawa_Island-ISS042.jpg|宇宙から見た沖縄島|画像：NASA／パブリックドメイン（Wikimedia Commons）
西表島|Iriomotejima_ISS039.jpg|宇宙から見た西表島|画像：Image Science and Analysis Laboratory, N／パブリックドメイン（Wikimedia Commons）
与那国島|Yonaguni_Island_Aerial_photograph.2012.jpg|空から見た与那国島|写真：国土地理院／Attribution（Wikimedia Commons）
虹の松原|Niji_no_Matsubara.jpg|虹の松原|写真：muneaki／CC BY-SA 3.0（Wikimedia Commons）
日南海岸|2021-01-07_Aoshima_Island_(Miyazaki)Aerial_photography青島_(宮崎県)DJI_0246_(2)空撮.jpg|空から見た日南海岸の青島|写真：松岡明芳／CC BY-SA 4.0（Wikimedia Commons）
酒田港|Port_of_Sakata,_-8_Dec._2011_a.jpg|酒田港|写真：Jun K from Sakata, Yamagata, Japan／CC BY-SA 2.0（Wikimedia Commons）
天橋立|2025年5月の天橋立.jpg|天橋立|写真：Asakumo／CC BY-SA 4.0（Wikimedia Commons）
日向灘|Hyūga_nada_01.jpg|日向灘と岩の島|写真：hirotomo t from japan／CC BY-SA 2.0（Wikimedia Commons）
津軽塗|Tsugaru_lacquerware_(Tsugarunuri).jpg|津軽塗|写真：Kaburamata／CC BY-SA 4.0（Wikimedia Commons）
天童将棋駒|Shogi_Ban_Koma.jpg|天童将棋駒|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
益子焼|Taisho-Showa_Period_Ko-Mashiko_Ware_Mado-e_Dobin_Window_Picture_Teapot_Brooklyn_Museum.jpg|益子焼|写真：ブルックリン美術館／制限なし（Wikimedia Commons）
小千谷ちぢみ|Ramie_fabric_from_Japan.jpg|小千谷ちぢみ|写真：Yasuo Kida／CC BY 2.0（Wikimedia Commons）
輪島塗|Wajimanurie.JPG|輪島塗|写真：fitm／CC BY-SA 3.0（Wikimedia Commons）
九谷焼|KUTANI_Ewer.JPG|九谷焼|写真：ReijiYamashina／CC BY-SA 3.0（Wikimedia Commons）
加賀友禅|加賀友禅染元_小川株式会社.jpg|加賀友禅の染め元|写真：Linkage2／CC BY-SA 3.0（Wikimedia Commons）
清水焼|Lobed_bowl_with_cherry_blossom_and_maple_design,_by_Nin'ami_Dohachi,_Edo_period,_1800s_AD,_ceramic,_overglaze_enamel_-_Tokyo_National_Museum_-_Tokyo,_Japan_-_DSC09340.jpg|清水焼|写真：Daderot／パブリックドメイン（Wikimedia Commons）
備前焼|Imbe_Bizen_Okayama_pref_Japan11n.jpg|備前焼|写真：663highland／CC BY 2.5（Wikimedia Commons）
熊野筆|巨大熊野筆01.jpg|大きな熊野筆|写真：Taisyo／CC BY 3.0（Wikimedia Commons）
博多織|Hakata_obi.JPG|博多織|写真：Ichiro Wada／CC BY-SA 3.0 cz（Wikimedia Commons）
大島紬|Dyeing_Oshima-tsumugi.jpg|大島紬の糸を染めるようす（むかしの写真）|写真：作者不明（戦前の写真）／パブリックドメイン（Wikimedia Commons）
野田のしょうゆ|Noda_montage.jpg|野田のしょうゆ|写真：京浜にけ ほか／CC BY-SA 4.0（Wikimedia Commons）
室蘭の製鉄|Muroran_Montage.jpg|室蘭市のようす|写真：水だらけのプール／CC BY-SA 4.0（Wikimedia Commons）
日立の電気機械|Hitachi-Daientotu1.jpg|日立市の大煙突|写真：のりまき／CC BY 3.0（Wikimedia Commons）
京浜工業地帯|Chidori_Canal.jpg|千鳥運河の工場|写真：Takuro1202／CC BY-SA 3.0（Wikimedia Commons）
中京工業地帯|Nagoya_Port_02.jpg|名古屋港|写真：Emran Kassim from Nagoya, Aichi, Japan／CC BY 2.0（Wikimedia Commons）
東海工業地域|Mount_Fuji_and_Port_of_Shimizu_from_Nihondaira.jpg|清水港と富士山|写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）
瀬戸内工業地域|Petrochemical_complex_of_tokuyama.jpg|徳山の石油化学コンビナート|写真：Suhobei／パブリックドメイン（Wikimedia Commons）
シリコンアイランド|256Kx4_DRAM.JPG|IC（集積回路）のチップ|写真：Redgrittybrick／CC BY-SA 3.0（Wikimedia Commons）
地熱発電（八丁原）|Hatchobaru_Geothermal_Power_Plant_Japan_-_panoramio.jpg|地熱発電|写真：Herman Darnel Ibrahi…／CC BY-SA 3.0（Wikimedia Commons）
新潟水俣病|Kanose_Denko_Kanose_plant_1976.jpg|原因の物質を出した工場（1976年）|写真：Qurren（修整）／Attribution（Wikimedia Commons）
イタイイタイ病|Cadmium_(48_Cd).jpg|原因になったカドミウム|写真：Hi-Res Images of Chemical Elements／CC BY 3.0（Wikimedia Commons）
四日市ぜんそく|四日市コンビナート_-_panoramio.jpg|四日市のコンビナート|写真：shikabane taro／CC BY 3.0（Wikimedia Commons）
江戸切子|Edokiriko.jpg|江戸切子|写真：user: TCK-hp／CC BY-SA 3.0（Wikimedia Commons）
岩槻人形|Iwatsukiningyo.jpg|岩槻人形|写真：Kurounmo／パブリックドメイン（Wikimedia Commons）
若狭湾の原子力発電所|Mihama_NPP_1975.jpg|美浜発電所（1975年）|写真：Qurren（修整）／Attribution（Wikimedia Commons）
信楽焼|071020_Shigaraki-touho_Oogoya_Koka_Shiga_pref_Japan01sjpg.jpg|信楽焼の店|写真：663highland／CC BY 2.5（Wikimedia Commons）
じゃがいも|Potatoes.jpg|じゃがいも|写真：Wikimedia Commonsの投稿者／パブリックドメイン（Wikimedia Commons）
てんさい|Zuckerrübe.jpg|てんさい|写真：User:MarkusHagenlocher／CC BY-SA 3.0（Wikimedia Commons）
たまねぎ（北海道）|Onions.jpg|たまねぎ|写真：Wikimedia Commonsの投稿者／GFDL 1.2（Wikimedia Commons）
パイロットファーム|Holstein_cows_large.jpg|乳牛（ホルスタイン）|写真：作者不明／パブリックドメイン（Wikimedia Commons）
八戸港|Kitanihonzosen1.JPG|八戸港のクレーンと船|写真：Ow00wo／CC BY-SA 3.0（Wikimedia Commons）
石巻港|Ishinomaki_city_center_area_Aerial_photograph.1984.jpg|空から見た石巻港|写真：国土交通省／Attribution（Wikimedia Commons）
りんご（長野）|Red_Apple.jpg|りんご|写真：Abhijit Tembhekar from Mumbai, India／CC BY 2.0（Wikimedia Commons）
かんぴょう|Kampyo.JPG|かんぴょう|写真：Sakurai Midori／CC BY-SA 3.0（Wikimedia Commons）
こんにゃくいも|Amorphophallus_konjac_CBM.png|コンニャクの絵|画像：ウォルター・フィッチ／パブリックドメイン（Wikimedia Commons）
焼津港|Port_of_Yaizu_2020-04_ac_(2).jpg|焼津港|写真：Asturio Cantabrio／CC BY-SA 4.0（Wikimedia Commons）
うなぎ|Anguilla_anguilla.jpg|うなぎ|写真：GerardM／CC BY-SA 3.0（Wikimedia Commons）
電照菊|Densyogiku.jpg|電照菊|写真：2zno1／CC BY-SA 4.0（Wikimedia Commons）
キャベツ（愛知）|Cabbage.jpg|キャベツ|写真：Bill Tarpenning／パブリックドメイン（Wikimedia Commons）
愛知用水|Aichi_Canal_01.jpg|愛知用水の水路|写真：Indiana jo／CC BY-SA 4.0（Wikimedia Commons）
豊川用水|富岡第１開水路.jpg|豊川用水の水路|写真：kmsnk／CC0（Wikimedia Commons）
明治用水|明治用水03.jpg|明治用水の頭首工|写真：おはぐろ蜻蛉／CC BY-SA 3.0（Wikimedia Commons）
松阪牛|Sliced_Matsusaka_wagyu_beef.jpg|松阪牛|写真：Schellack／CC BY 3.0（Wikimedia Commons）
水なす|水茄子の糠漬け（丸）.jpg|水なす|写真：Saichi31／CC0（Wikimedia Commons）
レモン|Lemon_-_whole_and_split.jpg|レモン|写真：Ivar Leidus／CC BY-SA 4.0（Wikimedia Commons）
ぶりの養殖|Seriola_quinqueradiata_(200810).jpg|ブリの若い魚|写真：E-190's／CC BY-SA 3.0（Wikimedia Commons）
い草|Juncus_effuses.jpg|い草|写真：Meggar／CC BY-SA 3.0（Wikimedia Commons）
宮崎牛・地鶏|Miyazaki_Beef_rib.jpg|宮崎牛・地鶏|写真：Miyuki Meinaka／CC BY-SA 4.0（Wikimedia Commons）
かぼす|Kabosu.jpg|かぼす|写真：Danny Wilde／パブリックドメイン（Wikimedia Commons）
ゴーヤー|Momordica_charantia1.jpg|ゴーヤー|写真：KENPEI／CC BY-SA 3.0（Wikimedia Commons）
ぶどう（岡山）|Autumn_Royal_grapes.jpg|ぶどう|写真：Bob Nichols, USDA ARS／パブリックドメイン（Wikimedia Commons）
にんにく|Opened_garlic_bulb_with_garlic_clove.jpg|にんにく|写真：Dubravko Sorić SoraZG on Flickr／CC BY 2.0（Wikimedia Commons）
あゆ（長良川）|Ayu_TamagawaChofu_0403241c.jpg|川をさかのぼるアユ|写真：Cory／CC BY-SA 3.0（Wikimedia Commons）
梨（千葉）|Pear-tree,katori-city,japan.JPG|梨|写真：katorisi／CC BY 3.0（Wikimedia Commons）
れんこん|JaRenkonLotus04CR.jpg|れんこん|写真：westwind／CC BY-SA 3.0（Wikimedia Commons）
吉野すぎ|Yosino-sugi.jpg|吉野杉の一枚板のテーブル|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
日高山脈|Hidaka_Mountains_ISS006-E-29797.jpg|宇宙から見た日高山脈|画像：NASA／パブリックドメイン（Wikimedia Commons）
夕張山地|Mt.Ashibetsu.JPG|夕張山地の芦別岳|写真：欅／CC BY-SA 3.0（Wikimedia Commons）
石狩平野|Sapporo_metropolitan_area.jpg|宇宙から見た石狩平野と札幌|画像：NASA／パブリックドメイン（Wikimedia Commons）
十勝平野|Tokachi_Plain_Landsat_photo.webp|宇宙から見た十勝平野|画像：国土地理院／CC BY 4.0（Wikimedia Commons）
サロマ湖|Lake_Saroma_East_View.jpg|サロマ湖|写真：Hokko-sha／CC0（Wikimedia Commons）
摩周湖|Hokkaido,_Japan,_Lake_Mashū,_2008.jpg|摩周湖|写真：Miya.m／CC BY-SA 3.0（Wikimedia Commons）
洞爺湖|130922_Lake_Toya_Toyako_Hokkaido_Japan03s3.jpg|洞爺湖|写真：663highland／CC BY 2.5（Wikimedia Commons）
羊蹄山|Yotei-zan-from-hirafu.jpg|羊蹄山|写真：Oga／CC BY-SA 3.0（Wikimedia Commons）
白神山地|Sirakami_santi.JPG|白神山地|写真：らんで／CC BY-SA 3.0（Wikimedia Commons）
十和田湖|Lake_Towada_from_Ohanabe_2008.jpg|十和田湖|写真：Soica2001 (talk)／パブリックドメイン（Wikimedia Commons）
奥羽山脈|20090321奥羽山脈Tagged.jpg|空から見た奥羽山脈と猪苗代湖|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
北上高地|種山から北東方面を望む.jpg|北上高地のながめ|写真：Js56hdvnju／CC BY-SA 3.0（Wikimedia Commons）
出羽山地|Mount_Chōkai.JPG|出羽山地の北にある鳥海山|写真：Qwert1234／CC BY-SA 3.0（Wikimedia Commons）
秋田平野|Paddy_fields_Akita.jpg|秋田平野|写真：over hilowsee from Akita, Japan／CC BY-SA 2.0（Wikimedia Commons）
田沢湖|Lake_Tazawa_and_Kansa-gū_20210213.jpg|田沢湖|写真：(Tea-making tea) 掬茶／CC BY-SA 4.0（Wikimedia Commons）
八郎潟|Oga_Peninsula_and_Hachirogata_Akita_Japan_SRTM.jpg|八郎潟と男鹿半島のあたりの地形（立体図）|画像：NASA（SRTM）／パブリックドメイン（Wikimedia Commons）
庄内平野|Shonai_Plain_Relief_Map,_SRTM-1.jpg|庄内平野のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
米沢盆地|Yonezawa_Basin_Relief_Map,_SRTM-1.jpg|米沢盆地のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
新庄盆地|Shinjo_Basin_Relief_Map,_SRTM-1.jpg|新庄盆地のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
猪苗代湖|Lake_Inawashiro_view_from_Mt.Bandai.jpg|猪苗代湖|写真：Stingfield／CC BY-SA 3.0（Wikimedia Commons）
阿武隈高地|霊山の紅葉２.JPG|阿武隈高地の霊山|写真：Koda6029／CC BY-SA 4.0（Wikimedia Commons）
関東平野|Kanto_Region_Japan_2003.png|宇宙から見た関東平野|画像：NASA／パブリックドメイン（Wikimedia Commons）
下総台地|Shimousa_Plateau_01.jpg|下総台地|写真：Σ64／CC BY 3.0（Wikimedia Commons）
芦ノ湖|Lake_Ashi_Aerial_photograph.1976.jpg|空から見た芦ノ湖|写真：国土交通省／Attribution（Wikimedia Commons）
浅間山|AsamaYamaS.jpg|浅間山|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
越後山脈|Nakanodake_from_Echigo-Komagatake_2008-05-07.jpg|越後山脈の中ノ岳|写真：Oyama no taisho／CC BY-SA 4.0（Wikimedia Commons）
富山平野|Toyama_Plain_Relief_Map,_SRTM-1.jpg|富山平野のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
飛騨山脈|Eboshidake_from_Niseeboshidake1997-8-14.jpg|飛騨山脈の烏帽子岳|写真：Alpsdake／パブリックドメイン（Wikimedia Commons）
木曽山脈|20101130木曽山脈.jpg|空から見た木曽山脈|写真：写真小僧 / 写真小僧 at ja.wikipedia／CC BY-SA 3.0（Wikimedia Commons）
赤石山脈|20091228南アルプスA100Tagged.jpg|空から見た赤石山脈|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
松本盆地|Matsumoto_Basin_Relief_Map,_SRTM-1.jpg|松本盆地のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
長野盆地|NaganoBonchi.jpg|空から見た長野盆地|写真：BehBeh／CC BY-SA 3.0（Wikimedia Commons）
諏訪湖|Suwako2.jpg|諏訪湖|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
八ヶ岳|Minami-Yatsugatake_from_Mt.Kitayokodake_05.jpg|八ヶ岳|写真：Σ64／CC BY-SA 3.0（Wikimedia Commons）
濃尾平野|Ikeda_Gifu_from_Mount_Ikeda.jpg|濃尾平野|写真：Alpsdake／CC BY-SA 3.0（Wikimedia Commons）
浜名湖|Lake_Hamana_Aerial_photograph.2006.jpg|空から見た浜名湖|写真：国土地理院／Attribution（Wikimedia Commons）
鈴鹿山脈|Mount_Gozaisho_from_Mount_Amagoi_2009-10-11.jpg|鈴鹿山脈の御在所岳|写真：Alpsdake／CC BY-SA 3.0（Wikimedia Commons）
紀伊山地|Hakkyo01.JPG|紀伊山地の八経ヶ岳|写真：Mass Ave 975／CC BY-SA 3.0（Wikimedia Commons）
奈良盆地|Nara_Basin_Relief_Map,_SRTM-1.jpg|奈良盆地のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
中国山地|Hyonosen01s1600.jpg|中国山地の氷ノ山|写真：663highland／CC BY 2.5（Wikimedia Commons）
中海|Lake_nakaumi_landsat.jpg|宇宙から見た中海|画像：Global Land Cover Facility／CC BY-SA 3.0（Wikimedia Commons）
筑紫平野|Tsukushi_Plain_Relief_Map,_SRTM-1.jpg|筑紫平野のあたりの地形（立体図）|画像：Batholith／パブリックドメイン（Wikimedia Commons）
筑紫山地|Sefuri02.JPG|筑紫山地の脊振山地|写真：Mass Ave 975／CC BY-SA 3.0（Wikimedia Commons）
雲仙岳|Fugendake_02_Pyroplastic_flow_area.JPG|雲仙岳|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
九州山地|Mt.Sobo.jpg|九州山地の祖母山|写真：As6673／パブリックドメイン（Wikimedia Commons）
富士五湖|20101130_Mount_Fuji.jpg|空から見た富士山と富士五湖|写真：写真小僧／CC BY-SA 3.0（Wikimedia Commons）
輪中|History-of-Waju.jpg|輪中ができるまでの図|画像：アセルス／CC0（Wikimedia Commons）
知床国立公園|140829_Track_Near_Furepe_Falls_Shiretoko_Hokkaido_Japan00s3.jpg|知床のフレペの滝のあたり|写真：663highland／CC BY 2.5（Wikimedia Commons）
釧路湿原国立公園|Kushirositsugen_Hosooka_Tenboudai01.jpg|釧路湿原と釧路川|写真：欅 (Keyaki)／CC BY-SA 3.0（Wikimedia Commons）
大雪山国立公園|Daisetsuzan_range_seen_looking_west_from_Kurodake.jpg|黒岳から見た大雪山|写真：Shirokazan／CC BY-SA 3.0（Wikimedia Commons）
支笏洞爺国立公園|Lake_Shikotsu_Mt_Monbetsu03n3200.jpg|支笏湖と紋別岳|写真：663highland／CC BY 2.5（Wikimedia Commons）
十和田八幡平国立公園|Lake_Towada_from_Ohanabe_2008.jpg|十和田湖|写真：Soica2001 (talk)／パブリックドメイン（Wikimedia Commons）
三陸復興国立公園|Jyoudogahama.jpg|浄土ヶ浜|写真：Junpei Satoh／CC BY-SA 3.0（Wikimedia Commons）
日光国立公園|Lake_chuzenji_and_kegon_waterfall.jpg|中禅寺湖と華厳滝|写真：Uraomote yamaneko／CC BY-SA 3.0（Wikimedia Commons）
尾瀬国立公園|Mt.Shibutsu_16.jpg|尾瀬ヶ原と至仏山|写真：Σ64／CC BY 3.0（Wikimedia Commons）
富士箱根伊豆国立公園|Asagiri_Highland_and_Mount_Fuji.JPG|朝霧高原と富士山|写真：Alpsdake／CC BY-SA 4.0（Wikimedia Commons）
小笠原国立公園|Minamijima.jpg|小笠原諸島の南島|写真：しんかわな／CC BY 3.0（Wikimedia Commons）
中部山岳国立公園|Kamikochi_and_Mount_Hotaka_1999-05-22.jpg|上高地から見た穂高岳|写真：alpsdake／CC0（Wikimedia Commons）
伊勢志摩国立公園|Ago_Bay_Sunset.jpg|英虞湾の夕日|写真：Miketukunibito／CC BY-SA 3.0（Wikimedia Commons）
吉野熊野国立公園|180429_Hashiguiiwa_Kushimoto_Wakayama_pref_Japan02bs.jpg|吉野熊野国立公園の橋杭岩|写真：663highland／CC BY-SA 4.0（Wikimedia Commons）
瀬戸内海国立公園|Sensuizima.jpg|瀬戸内海国立公園の鞆の浦と仙酔島|写真：As6022014／CC BY 3.0（Wikimedia Commons）
大山隠岐国立公園|Daisen_in_Autumn.jpg|大山隠岐国立公園の大山|写真：Reggaeman／CC BY-SA 3.0（Wikimedia Commons）
足摺宇和海国立公園|Tosashimizu_Ashizuri_Cape_1.jpg|足摺宇和海国立公園の足摺岬|写真：京浜にけ／CC BY-SA 3.0（Wikimedia Commons）
阿蘇くじゅう国立公園|Mt.Aso_and_caldera01.jpg|阿蘇くじゅう国立公園|写真：Miya.m／CC BY-SA 3.0（Wikimedia Commons）
雲仙天草国立公園|Fugendake_02_Pyroplastic_flow_area.JPG|雲仙普賢岳の火砕流のあと|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
霧島錦江湾国立公園|Summit_of_Sakurajima.jpg|霧島錦江湾国立公園の桜島|写真：Nerotaso／CC BY-SA 3.0（Wikimedia Commons）
屋久島国立公園|Jhomonsugi_in_Yaku_Island_Japan_001.JPG|屋久島の縄文杉|写真：Yosemite／CC BY-SA 3.0（Wikimedia Commons）
奄美群島国立公園|Mangrove_in_amami.JPG|奄美大島のマングローブ|写真：Vanquish0／CC BY-SA 3.0（Wikimedia Commons）
やんばる国立公園|Hedo_Utaki.jpg|辺戸岬から見た辺戸御嶽|写真：Tomokazu Kitjaima／CC BY-SA 3.0（Wikimedia Commons）
西表石垣国立公園|Mariyudo_iriomote_2007-04-05.jpg|西表島のマリユドゥの滝|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
磐梯朝日国立公園|Dainiti_onisi.JPG|飯豊山地の大日岳と御西岳|写真：eulemur flvus／パブリックドメイン（Wikimedia Commons）
上信越高原国立公園|Akiyamago_2005_003.jpg|秋山郷|写真：Kropsoq／CC BY-SA 3.0（Wikimedia Commons）
山陰海岸国立公園|Genbudo_Park_in_Toyooka_Hyogo.JPG|玄武洞|写真：Hashi photo／CC BY-SA 3.0（Wikimedia Commons）
南アルプス国立公園|13_Arakawadake_from_Shiomidake_2000-7-9.jpg|塩見岳から見た荒川三山|写真：Alpsdake／パブリックドメイン（Wikimedia Commons）
秩父多摩甲斐国立公園|Kakuenpou_in_autumn.jpg|昇仙峡の覚円峰|写真：Captain76／CC BY-SA 3.0（Wikimedia Commons）
東海道新幹線|Series-N700a-Mt.Fuji.jpg|東海道新幹線|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
山陽新幹線|Kakogawa-Bridge-N700A.jpg|山陽新幹線|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
九州新幹線|YatsushiroSeaN700.jpg|九州新幹線|写真：Junpei5885／CC BY-SA 3.0（Wikimedia Commons）
西九州新幹線|N700S-Y4_Kamome-29.jpg|西九州新幹線|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
東北新幹線|Series-E5-U2_Hayabusa-30.jpg|東北新幹線|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
北海道新幹線|JRH_H5_H2_JRE_E5_U14_Shin-Hakodate-Hokuto_Station_north_20160406.jpg|北海道新幹線|写真：Rsa／CC BY-SA 3.0（Wikimedia Commons）
上越新幹線|JOETSU-Shinkansen_Type_E7.jpg|上越新幹線|写真：Toki200／CC BY-SA 4.0（Wikimedia Commons）
北陸新幹線|SeriesE7-F19.jpg|北陸新幹線|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
山形新幹線|Series-E8_G7_Tsubasa-128.jpg|山形新幹線|写真：MaedaAkihiko／CC0（Wikimedia Commons）
秋田新幹線|E6_Z14_Komachi_20140107.jpg|秋田新幹線|写真：Syuzo Tsushima／CC BY 2.0（Wikimedia Commons）
新千歳空港|New_Chitose_Airport.jpg|新千歳空港|写真：Hykw-a4／CC BY-SA 3.0（Wikimedia Commons）
羽田空港|Tokyo-International-Airport_Satellite.jpg|羽田空港|写真：MaedaAkihiko／CC BY-SA 4.0（Wikimedia Commons）
成田国際空港|Narita_International_Airport_Terminal_1.JPG|成田国際空港|写真：名無し野電車区／CC BY-SA 3.0（Wikimedia Commons）
中部国際空港|Centrair_Terminal1-20220514-1.jpg|中部国際空港|写真：Nryate／CC BY-SA 4.0（Wikimedia Commons）
関西国際空港|Kix_aerial_photo.jpg|関西国際空港|写真：Tdk／CC BY-SA 3.0（Wikimedia Commons）
福岡空港|Fukuoka_Airport_Domestic_Terminal.jpg|福岡空港|写真：Nkmr844／CC BY-SA 4.0（Wikimedia Commons）
那覇空港|Naha_Airport13s3s4410.jpg|那覇空港|写真：663highland／CC BY 2.5（Wikimedia Commons）
関門橋|Kanmon-3.jpg|関門橋|写真：Wikimedia Commonsの投稿者／CC BY-SA 3.0（Wikimedia Commons）
明石海峡大橋|Akashi_Bridge.JPG|明石海峡大橋|写真：Tysto／パブリックドメイン（Wikimedia Commons）
瀬戸大橋|JP-Kagawa-Great-Seto-Bridge-Minami_Bisan-Seto-Bridge.jpg|瀬戸大橋|写真：Kanchi1979／CC BY-SA 4.0（Wikimedia Commons）
大鳴門橋|Big_Naruto_Bridge04n3872.jpg|大鳴門橋|写真：663highland／CC BY 2.5（Wikimedia Commons）
名古屋港|Nagoya_Port_Aichi_pref_Japan01s8.jpg|空から見た名古屋港|写真：663highland／CC BY 2.5（Wikimedia Commons）
横浜港|Airborne_imagery_Yokohama_City_(4274354758).jpg|空から見た横浜|写真：Kentaro Iemoto from Tokyo, Japan／CC BY-SA 2.0（Wikimedia Commons）
神戸港|151229_Kobe_Port_Japan01bs.jpg|空から見た神戸港|写真：663highland／CC BY 2.5（Wikimedia Commons）
"""


def parse_point(text):
    lat, lon = map(float, text.split(","))
    return lat, lon


LEVEL_ITEMS = []
for _index, _row in enumerate(LEVEL_ROWS.strip().splitlines()):
    _tab, _kind, _level, _key, _reading, _pids, _position, _place, _text, _clue = _row.split("|")
    _item = dict(id="c" + hashlib.sha1(_key.encode("utf-8")).hexdigest()[:8], tab=_tab, kind=_kind, level=int(_level), key=_key,
                 name=re.sub(r"（[^（）]*）$", "", _key), reading=_reading, pids=_pids.split(),
                 place=_place, text=_text, clue=_clue)
    _points = _position.split(";")
    if len(_points) > 1:
        _item["line"] = [parse_point(point) for point in _points]
    else:
        _item["point"] = _position
    LEVEL_ITEMS.append(_item)
EXISTING_STORY_LEVELS = {}
for _row in EXISTING_LEVEL_ROWS.strip().splitlines():
    _pid, _name, _level, _tab = _row.split("|")
    EXISTING_STORY_LEVELS[f"{_pid}|{_name}"] = (int(_level), _tab)
LEVEL_SOURCES = {
    "land": ("国土地理院｜地理院地図", "https://maps.gsi.go.jp/"),
    "coast": ("国土地理院｜地理院地図", "https://maps.gsi.go.jp/"),
    "nature": ("環境省｜日本の国立公園", "https://www.env.go.jp/park/"),
    "transport": ("国土交通省｜交通・社会資本", "https://www.mlit.go.jp/"),
    "industry": ("農林水産省｜都道府県の農林水産業", "https://www.maff.go.jp/j/tokei/"),
    "factory": ("経済産業省｜製造業・伝統的工芸品", "https://www.meti.go.jp/policy/mono_info_service/mono/nichiyo-densan/"),
}


def commons_photo(file, caption, credit):
    name = file.replace(" ", "_")
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    thumb = f"500px-{name}" + (".png" if name.lower().endswith((".svg", ".tif", ".tiff")) else "")
    return {"src": f"https://upload.wikimedia.org/wikipedia/commons/thumb/{digest[0]}/{digest[:2]}/{name}/{thumb}",
            "page": "https://commons.wikimedia.org/wiki/File:" + name, "caption": caption, "credit": credit}


LEVEL_PHOTOS = {}
for _row in LEVEL_PHOTO_ROWS.strip().splitlines():
    _key, _file, _caption, _credit = _row.split("|")
    LEVEL_PHOTOS[_key] = commons_photo(_file, _caption, _credit)

# ---- photos in the separate binary file (static/chiri_images.bin) -----------------------------
PHOTO_BIN_NAME = "chiri_images.bin"
PHOTO_BIN_PATH = Path(__file__).with_name("static") / PHOTO_BIN_NAME


def load_photo_index(path=PHOTO_BIN_PATH):
    """The file starts with b"CMGB1", a 4-byte index length and a JSON index {key: [offset, length]}."""
    try:
        with open(path, "rb") as handle:
            if handle.read(5) != b"CMGB1":
                return {}, 0
            size = int.from_bytes(handle.read(4), "big")
            index = json.loads(handle.read(size))
            return index, 9 + size
    except (OSError, ValueError):
        return {}, 0


PHOTO_INDEX, PHOTO_DATA_START = load_photo_index()


def photo_key(src):
    return hashlib.sha1(src.encode("utf-8")).hexdigest()[:16]


def bin_photo(photo):
    """Point a photo at its bytes in the binary file. Keep the URL only when the file lacks it."""
    if not photo:
        return None
    key = photo.get("key") or photo_key(photo["src"])
    entry = PHOTO_INDEX.get(key)
    shown = {k: photo[k] for k in ("caption", "credit", "page") if k in photo}
    if entry:
        return {**shown, "bin": [PHOTO_DATA_START + entry[0], entry[1]]}
    return {**shown, "src": photo["src"]} if photo.get("src") else None


def item_story(pid, item, index):
    """Added items use the same card format as the industry cards: one marker and one card each."""
    point = project(pid, item["point"]) if item.get("point") else None
    line = [project(pid, f"{lat},{lon}") for lat, lon in item["line"]] if item.get("line") else None
    if line and not point:
        # The marker goes on the station nearest the prefecture's capital, so it stays on this map.
        cx, cy = project(pid, CAPITAL_POINTS[pid])
        point = min(line, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
    story = dict(key=item["id"], name=item["name"], reading=item["reading"], category=item["kind"],
                 intro=item["text"], level=item["level"], tab=item["tab"], clue=item["clue"],
                 place={"label": item.get("place") or item["name"], "point": point},
                 source=LEVEL_SOURCES[item["tab"]][1], source_label=LEVEL_SOURCES[item["tab"]][0],
                 icon=TOPIC_ICONS.get(item["kind"]), item_id=item["id"], photo_key=item["key"])
    if line:
        story["line"] = line
    return story


def level_content(pid):
    """Every card for one prefecture with its level and tab. Numbers follow the order shown."""
    info = PREFECTURE_INFO[pid]
    stories = []
    for story in EXAM_STORIES[pid]:
        level, tab = EXISTING_STORY_LEVELS.get(f"{pid}|{story['name']}", (1, "industry"))
        if level <= MAX_LEVEL:
            stories.append({**story, "level": level, "tab": tab})
    taken = {story["name"] for story in stories} | {info["land"]}
    land = []
    for index, item in enumerate(LEVEL_ITEMS):
        if pid not in item["pids"] or item["name"] in taken or item["level"] > MAX_LEVEL:
            continue
        taken.add(item["name"])
        if item["tab"] == "land":
            point = project(pid, item["point"])
            land.append(dict(key=item["id"], name=item["name"], reading=item["reading"], kind=item["kind"],
                             level=item["level"], text=item["text"], clue=item["clue"], point=point,
                             item_id=item["id"], photo_key=item["key"]))
        else:
            stories.append(item_story(pid, item, index))
    return stories, land


def level_photos(pid, stories, land):
    photos = {}
    for name, photo in FEATURE_PHOTOS.get(pid, {}).items():
        converted = bin_photo(photo)
        if converted:
            photos[name] = converted
    for entry in [*stories, *land]:
        item_id = entry.get("item_id")
        if item_id is None:
            continue
        photo = LEVEL_PHOTOS.get(entry["photo_key"])
        converted = bin_photo(photo) if photo else None
        if converted:
            photos[entry["name"]] = converted
    return photos


def level_tabs(pid, level, stories, land):
    tabs = ["capital", "land"]
    for tab in ("coast", "industry", "factory", "transport", "nature"):
        if any(story["tab"] == tab and story["level"] <= level for story in stories):
            tabs.append(tab)
    return tabs


# Kinds that may stand in for each other as wrong choices when a kind has few examples.
KIND_GROUPS = {}
for _group in (("橋", "トンネル", "道路"), ("海岸", "浜", "砂丘", "海"), ("工業地帯", "工業地域"),
               ("IC", "エネルギー", "工業都市"), ("山地", "山脈"), ("湾", "海峡"), ("半島", "岬"),
               ("用水", "畜産", "畑作", "稲作", "林業"), ("漁港", "港")):
    for _kind in _group:
        KIND_GROUPS[_kind] = _group
TAB_QUESTION_WORDS = {"coast": "海・島", "factory": "工業", "transport": "交通", "nature": "国立公園"}


def level_question_pool(pid):
    """One pool for all levels. Each question carries the lowest level that shows its card."""
    info = PREFECTURE_INFO[pid]
    name = info["name"]
    region = region_of(pid)[0]
    others = sorted((other for other in PREFECTURE_INFO if other != pid),
                    key=lambda other: (region_of(other)[0] != region, abs(int(other) - int(pid))))
    base = DISCOVERY[pid]["question_pool"]
    stories, land = LEVEL_CONTENT[pid]
    own = {story["name"] for story in stories} | {entry["name"] for entry in land} | {info["land"]}
    pool = []

    def add(code, skill, level, question):
        pool.append({**question, "id": f"geography.discovery.{pid}.level.{code}", "skill": skill, "level": level})

    # Earlier questions keep their ids, so records and graduation stay continuous.
    for skill in ("capital", "emblem"):
        pool.append({**base[skill][0], "level": 1})
    for question in base["map"]:
        pool.append({**question, "level": 1})
    by_intro = {story["intro"]: EXISTING_STORY_LEVELS.get(f"{pid}|{story['name']}", (1, "industry"))
                for story in EXAM_STORIES[pid]}
    for question in base["industry"]:
        level, tab = by_intro.get(question["explanation"], (1, "industry"))
        if level <= MAX_LEVEL:
            pool.append({**question, "level": level, "skill": TAB_SKILLS[tab]})

    def choices_for(entry, kind, tab):
        group = KIND_GROUPS.get(kind, (kind,))
        found = {entry["name"]: entry["reading"]}
        for rank in (lambda x: x["kind"] == kind, lambda x: x["kind"] in group, lambda x: x["tab"] == tab):
            for other in others:
                for item in OTHER_ITEMS[other]:
                    if len(found) == 3:
                        break
                    if rank(item) and item["name"] not in own and item["name"] not in found:
                        found[item["name"]] = item["reading"]
            if len(found) == 3:
                break
        return found

    def item_question(code, entry, kind, tab, skill):
        found = choices_for(entry, kind, tab)
        if len(found) < 3:
            return
        clue = entry.get("clue")
        prompt = f"{clue}は？" if clue else f"{name}の地図にあった{kind}は？"
        add(code, skill, entry["level"], dict(
            prompt=prefecture_prompt(name, prompt) if not clue else prompt,
            options=[quiz_label(n, r) for n, r in found.items()], readings=list(found.values()),
            correct="0", explanation=entry.get("intro") or entry.get("text", "")))

    for entry in land:
        item_question(f"land.{entry['key']}", entry, entry["kind"], "land", "map")
    for story in stories:
        if "item_id" in story:
            item_question(f"{story['tab']}.{story['key']}", story, story["category"], story["tab"],
                          TAB_SKILLS[story["tab"]])
    return pool


# The skill order for each level. After the four basics, the other tabs take turns.
LEVEL_EXTRA_SKILLS = {
    1: ("transport", "coast", "industry", "map"),
    2: ("coast", "transport", "nature", "factory", "industry", "map"),
    3: ("coast", "factory", "transport", "nature", "map", "industry"),
}


def level_slots(pool, level):
    available = {}
    for question in pool:
        if question["level"] <= level:
            available[question["skill"]] = available.get(question["skill"], 0) + 1
    slots = ["capital", "emblem", "map", "industry"]
    for skill in slots:
        available[skill] -= 1
    order = LEVEL_EXTRA_SKILLS[level]
    while len(slots) < LEVEL_COUNTS[level]:
        added = False
        for skill in order:
            if len(slots) == LEVEL_COUNTS[level]:
                break
            if available.get(skill, 0) > 0:
                slots.append(skill)
                available[skill] -= 1
                added = True
        if not added:
            raise ValueError(f"not enough questions for level {level}")
    return slots


LEVEL_CONTENT = {pid: level_content(pid) for pid in PREFECTURE_INFO}
# Names other prefectures teach, used for wrong choices.
OTHER_ITEMS = {
    pid: [{"name": s["name"], "reading": s["reading"], "kind": s["category"], "tab": s["tab"]}
          for s in stories if "item_id" in s]
    + [{"name": e["name"], "reading": e["reading"], "kind": e["kind"], "tab": "land"} for e in land]
    for pid, (stories, land) in LEVEL_CONTENT.items()
}
LEVEL_POOLS = {pid: level_question_pool(pid) for pid in PREFECTURE_INFO}
LEVEL_SLOTS = {pid: {level: level_slots(pool, level) for level in LEVEL_COUNTS} for pid, pool in LEVEL_POOLS.items()}
for _pid, (_stories, _land) in LEVEL_CONTENT.items():
    DISCOVERY[_pid].update(
        # Cards and questions that already exist are sent once; these lists point at them by key or id.
        level_stories=[{"ref": story["key"], "level": story["level"], "tab": story["tab"]}
                       if "item_id" not in story else story for story in _stories],
        land_extras=_land,
        photos=level_photos(_pid, _stories, _land),
        level_tabs={level: level_tabs(_pid, level, _stories, _land) for level in LEVEL_COUNTS},
        level_slots=LEVEL_SLOTS[_pid],
        level_pool=[{"ref": q["id"], "level": q["level"], "skill": q["skill"]}
                    if not q["id"].startswith(f"geography.discovery.{_pid}.level.") else q
                    for q in LEVEL_POOLS[_pid]],
    )


def level_question(pid, level, index, ident):
    slots = LEVEL_SLOTS[pid][level]
    if index >= len(slots):
        raise ValueError("invalid question")
    for question in LEVEL_POOLS[pid]:
        if question["id"] == ident and question["skill"] == slots[index] and question["level"] <= level:
            return question
    raise ValueError("invalid question")


def level_menu_id(code, level):
    keys = {level: key for level, key, _, _ in LEVELS} | {level: key for level, (key, _, _) in PLANNED_LEVELS.items()}
    return f"geography.discovery.{code}.2" if level == 1 else f"geography.discovery.{code}.{keys[level]}"


V7_MENUS = MENUS
LEVEL_MENUS = {}
for _code, _name, _lo, _hi in REGIONS:
    for _level, _key, _label, _count in LEVELS:
        _ident = level_menu_id(_code, _level)
        _previous = V7_MENUS[f"geography.discovery.{_code}.2"]
        LEVEL_MENUS[_ident] = {
            **_previous,
            "menu_id": _ident, "category_id": f"{_code}_2" if _level == 1 else f"{_code}_{_key}",
            "label": f"{'全国' if _code == 'all' else _name}の都道府県を1つ発見（{_label}）",
            "level": _level, "level_label": _label,
            "difficulty_id": f"discovery_{_key}", "difficulty_order": _level,
            "question_count_default": _count, "planned_question_count": _count,
            "estimated_duration_ms": 120_000 + _level * 90_000 + _count * 30_000,
            "skill_ids": [f"geography.discovery.{skill}" for skill in SKILLS if skill != "reasoning"],
            "next_menu_ids": [level_menu_id(_code, _level + 1)] if _level < MAX_LEVEL else [],
            "age_min": 1, "age_max": 100,
            "selection_instructions": ["都道府県のピースを地図にはめる",
                                       f"{_label}の内容を、地図のタブで発見する",
                                       f"県庁所在地・県章・地形・産業などから{_count}問に答える"],
        }


def catalog():
    def entry(kind, ident, payload):
        return dict(schema_version=1, source_app=SOURCE, content_version=LEVEL_VERSION,
                    entry_type=kind, entry_id=ident, payload=payload)
    for key, name in SKILLS.items():
        ident = f"geography.discovery.{key}"
        yield entry("skill", ident, dict(skill_id=ident, label=name))
    for ident, menu in LEVEL_MENUS.items():
        yield entry("menu", ident, menu)
    for pid, pool in LEVEL_POOLS.items():
        for q in pool:
            yield entry("question", q["id"], dict(
                question_id=q["id"], prompt=q["prompt"], label=q["prompt"], skill_ids=[f"geography.discovery.{q['skill']}"],
                question_family_id=f"geography.discovery.{q['skill']}", prefecture_id=pid, level=q["level"],
                menu_ids=[key for key, menu in LEVEL_MENUS.items()
                          if pid in menu["prefectures"] and menu["level"] >= q["level"]],
                assessment_method="automatic", correct_option_id=q["correct"]))
    # 地図記号名人（2027-01-01から「きょうやること」・みまもりに出す）。版は記号の決まりの版。
    def symbol_entry(kind, ident, payload):
        return dict(schema_version=1, source_app=SOURCE, content_version=SYMBOL_TEST_VERSION,
                    entry_type=kind, entry_id=ident, payload=payload)
    yield symbol_entry("skill", "geography.discovery.symbol", dict(skill_id="geography.discovery.symbol", label="地図記号"))
    for ident, menu in SYMBOL_MENUS.items():
        yield symbol_entry("menu", ident, menu)
    for level, ident in SYMBOL_TEST_MENUS.items():
        for key, item in SYMBOLS.items():
            if item["step"] > level:
                continue
            name = re.sub(r"\{([^|{}]+)\|[^{}]+\}", r"\1", item["name"])
            yield symbol_entry("question", ident + "." + key, dict(
                question_id=ident + "." + key, prompt="この地図記号は、何を表す？（" + name + "）", label=name,
                skill_ids=["geography.discovery.symbol"], question_family_id="geography.discovery.symbol",
                symbol_id=key, level=item["step"], menu_ids=[ident], assessment_method="automatic", correct_option_id=key))


REGION_TEST_MENU = "geography.regions.japan"
REGION_TEST_VERSION = "geography-regions-1"
REGION_TEST_KEYS = ("hokkaido", "tohoku", "kanto", "chubu", "kinki", "chugoku",
                    "shikoku", "kyushu", "okinawa")


def build_region_records(raw, profile, now=None):
    attempt = UUID(raw["id"])
    lo, hi = parse(raw["started"]), parse(raw["ended"])
    questions, intervals = raw["questions"], raw["intervals"]
    total = len(REGION_TEST_KEYS)
    if (attempt.version != 4 or raw.get("content_version") != REGION_TEST_VERSION
            or raw.get("status") != "completed" or not lo <= hi <= (now or datetime.now(timezone.utc)) + timedelta(minutes=5)
            or not isinstance(questions, list) or len(questions) != total
            or not isinstance(intervals, list) or len(intervals) > 500):
        raise ValueError("invalid region test")
    events = []

    def add(when, kind, payload, question=None, occurrence=None, segment=None):
        events.append((when, kind, payload, question, occurrence, segment))

    add(lo, "session_started", dict(menu_id=REGION_TEST_MENU, category_id="japan_regions",
        difficulty_id="regions", planned_question_count=total, mode="challenge",
        settings_snapshot={"activity": "japan_regions", "question_count": total}))
    previous, seen, correct = lo, set(), 0
    for index, question in enumerate(questions, 1):
        target, choice = question["target"], question["choice"]
        shown, answered = parse(question["shown"]), parse(question["answered"])
        if (target not in REGION_TEST_KEYS or target in seen or choice not in REGION_TEST_KEYS
                or not previous <= shown <= answered <= hi):
            raise ValueError("invalid region answer")
        previous = answered
        seen.add(target)
        question_id = REGION_TEST_MENU + "." + target
        occurrence = str(uuid5(attempt, question_id))
        add(shown, "item_presented", dict(presentation_kind="first", parent_occurrence_id=None,
            order=index, answer_exposed_before=False, choice_order=list(REGION_TEST_KEYS)), question_id, occurrence)
        correct += int(target == choice)
        add(answered, "response_submitted", dict(response_index=1, response_status="answered",
            assessment_method="automatic", is_correct=target == choice, input_method="speech",
            response_value={"choice_id": choice, "region_id": target, "skill": "region"},
            support_before_response={"hint_count": 0, "explanation_seen": False, "answer_seen": False,
                                     "worked_example_seen": False, "parent_help": False},
            answer_latency_ms=int((answered - shown).total_seconds() * 1000)), question_id, occurrence)
    previous = lo
    for index, pair in enumerate(intervals):
        a, b = map(parse, pair)
        duration = round((b - a).total_seconds() * 1000)
        if not previous <= a < b <= hi or duration > 180_000:
            raise ValueError("invalid region interval")
        previous = b
        add(b, "time_interval_closed", dict(start_at=iso(a), end_at=iso(b), active_ms=duration,
            timing_quality="complete", phase="other"), segment=str(uuid5(attempt, f"interval:{index}")))
    add(hi, "session_ended", dict(status="completed", answered_count=total, first_correct_count=correct))
    records = []
    for sequence, (when, kind, payload, question, occurrence, segment) in enumerate(
            sorted(events, key=lambda event: event[0]), 1):
        event = dict(schema_version=1, source_app=SOURCE, profile_id=profile, attempt_id=str(attempt),
            event_id=str(uuid5(attempt, f"event:{sequence}")), app_version="6.0.0",
            content_version=REGION_TEST_VERSION, event_type=kind, occurred_at=iso(when), sequence=sequence,
            question_id=question, occurrence_id=occurrence, segment_id=segment, payload=payload)
        event["event_hash"] = hashlib.sha256(json.dumps(event, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        records.append(event)
    medal = dict(source_app=SOURCE, profile_id=profile, attempt_id=str(attempt), category_key="japan_regions",
        category_label="日本列島の種類", stamp_char="地", reading="ち", difficulty="regions",
        correct_count=correct, total_count=total, grade=medal_grade(correct, total), finished_at=iso(hi))
    return records, medal


EMBLEM_TEST_MENU = "geography.emblems.japan"
EMBLEM_TEST_VERSION = "geography-emblems-1"
EMBLEM_TEST_COUNT = 5


# ── 地図記号名人（2027-01-01） ─────────────────────────────────────────────
# 記号の形は国土地理院「地図記号一覧（電子地形図25000）」に合わせて描いたもの（地図記号は許可・出典の表示なしで使える）。
# 横に出す絵も自作。文の {漢字|よみ} は、画面ではふりがな、読み上げでは漢字のまま。
# step 1（身近な記号）が全部正解になると step 2、それも全部正解になると step 3、step 4 の記号も出る。
SYMBOL_TEST_MENU = "geography.symbols.japan"
SYMBOL_TEST_VERSION = "geography-symbols-1"
SYMBOL_TEST_COUNT = 5


def _symbol_svg(body, width=8):
    return ('<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g fill="none" stroke="#231815" '
            f'stroke-width="{width}" stroke-linejoin="miter">{body}</g></svg>')


def _symbol_picture(body):
    return ('<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</g></svg>')


_BATONS = ('<g stroke-width="9" stroke="#8a5a2b"><path d="M28 10L62 74M72 10L38 74"/></g>'
           '<g stroke-width="12" stroke="#3d2a18"><path d="M64 78L70 90M36 78L30 90"/></g>')
_BUN = '<text x="50" y="{y}" font-size="{size}" text-anchor="middle" font-weight="700" fill="#2b3440" font-family="serif">文</text>'
_RAYS = "".join(f'<path d="M50 {a}V{b}" transform="rotate({turn} 50 50)"/>' for a, b in ((25, 5),) for turn in range(0, 360, 45))
_TEETH = "".join(f'<path d="M50 29V14" transform="rotate({turn} 50 50)"/>' for turn in (0, 45, 135, 180, 225, 315))

# key, step, 名前, よみ, 声で言うことば, 似ている記号, ヒント, 説明, 記号, 横に出す絵
SYMBOLS = {row[0]: dict(zip(("step", "name", "reading", "forms", "near", "hint", "origin", "svg", "picture"), row[1:])) for row in (
    ("school", 1, "{小|しょう}・{中学校|ちゅうがっこう}", "しょう・ちゅうがっこう", "小学校、中学校、小中学校、しょうがっこう、ちゅうがっこう、しょうちゅうがっこう、学校、がっこう", "koukou",
     "{漢字|かんじ}の「{文|ぶん}」の{形|かたち}だよ。{文字|もじ}の{読|よ}み{書|か}きを{習|なら}うところは、どこかな？",
     "{漢字|かんじ}の「{文|ぶん}」の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M50 10V30M14 31H86M30 33L78 88M70 33L22 88"/>', 10),
     _symbol_picture('<rect x="14" y="8" width="72" height="84" rx="5" fill="#fff" stroke="#7a8fa6" stroke-width="3"/><path d="M14 24H86M14 78H86" stroke="#cfe0ee" stroke-width="2"/>' + _BUN.format(y=68, size=50))),
    ("post", 1, "{郵便局|ゆうびんきょく}", "ゆうびんきょく", "郵便", "koban、fire",
     "「〒」のマークを{丸|まる}でかこんだ{形|かたち}だよ。{手紙|てがみ}を{出|だ}すところは、どこかな？",
     "「〒」のマークを{丸|まる}でかこんだ{記号|きごう}です。",
     _symbol_svg('<circle cx="50" cy="50" r="41"/><path d="M12 33H88M9 53H91M50 53V91"/>'),
     _symbol_picture('<path d="M22 92V34a28 26 0 0 1 56 0V92Z" fill="#d8392b" stroke="#8f1f16" stroke-width="3"/><rect x="31" y="35" width="38" height="8" rx="3" fill="#3a1512"/><path d="M36 56H64M36 66H64M50 66V84" stroke="#fff" stroke-width="5" fill="none"/>')),
    ("koban", 1, "{交番|こうばん}", "こうばん", "降板、駐在所", "keisatsu、fire",
     "{警察官|けいさつかん}が{持|も}つ{警棒|けいぼう}を、2{本|ほん}ばってんに{重|かさ}ねた{形|かたち}だよ。おまわりさんがいる{町|まち}の{小|ちい}さな{建物|たてもの}は、{何|なに}かな？",
     "{警察官|けいさつかん}が{持|も}つ{警棒|けいぼう}を、2{本|ほん}{交差|こうさ}させた{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M26 8L74 92M74 8L26 92"/>'), _symbol_picture(_BATONS)),
    ("fire", 1, "{消防署|しょうぼうしょ}", "しょうぼうしょ", "消防、しょうぼう、消防所", "koban、hospital",
     "{昔|むかし}の{火消|ひけ}しが{使|つか}った「さすまた」という{道具|どうぐ}の{形|かたち}だよ。{火事|かじ}のときに{出動|しゅつどう}するのは、どこからかな？",
     "{昔|むかし}、{火事|かじ}のときに{使|つか}った「さすまた」という{道具|どうぐ}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M50 92V52M14 10C14 38 30 52 50 52S86 38 86 10"/>'),
     _symbol_picture('<path d="M50 94V46" stroke="#a5713c" stroke-width="8"/><path d="M50 50V40M22 8C20 30 32 42 50 42S80 30 78 8" fill="none" stroke="#6d7b88" stroke-width="7"/><path d="M42 54H58M42 62H58" stroke="#c23a2b" stroke-width="4"/>')),
    ("hospital", 1, "{病院|びょういん}", "びょういん", "美容院", "fire、temple",
     "{十字|じゅうじ}のしるしが{入|はい}っているね。けがや{病気|びょうき}を{治|なお}すところは、どこかな？",
     "{昔|むかし}の{軍隊|ぐんたい}で、けがや{病気|びょうき}の{手当|てあ}てをした「{衛生隊|えいせいたい}」のしるしをもとにした{記号|きごう}です。",
     _symbol_svg('<path d="M16 12H84V64L50 90L16 64Z"/><path d="M50 26V68M29 47H71"/>', 7),
     _symbol_picture('<path d="M38 26V16H62V26" fill="none" stroke="#6b4a2b" stroke-width="5"/><rect x="10" y="26" width="80" height="60" rx="8" fill="#c79a63" stroke="#6b4a2b" stroke-width="3"/><circle cx="50" cy="56" r="21" fill="#fff"/><path d="M50 43V69M37 56H63" stroke="#2f7d5b" stroke-width="9" stroke-linecap="butt"/>')),
    ("shrine", 1, "{神社|じんじゃ}", "じんじゃ", "じんじゃー、鳥居、とりい", "temple",
     "{入|い}り{口|ぐち}に{立|た}つ「{鳥居|とりい}」の{形|かたち}だよ。{初詣|はつもうで}で{鳥居|とりい}をくぐるところは、どこかな？",
     "{入|い}り{口|ぐち}に{立|た}っている「{鳥居|とりい}」の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M10 16H90M26 16V92M74 16V92M26 42H74"/>'),
     _symbol_picture('<path d="M0 92H100" stroke="#8bb174" stroke-width="8"/><path d="M8 16Q50 26 92 16" fill="none" stroke="#3a2a22" stroke-width="8"/><path d="M14 25H86M30 26L26 90M70 26L74 90M22 44H78" fill="none" stroke="#d9432c" stroke-width="8"/>')),
    ("temple", 1, "{寺院|じいん}（お{寺|てら}）", "じいん。おてら", "寺院、お寺、寺、てら、おてら、じいん、自院、次院", "shrine",
     "「まんじ」という{形|かたち}だよ。{仏様|ほとけさま}がいるところは、どこかな？",
     "{仏教|ぶっきょう}で{使|つか}う「まんじ」という{形|かたち}の{記号|きごう}です。",
     _symbol_svg('<path d="M16 14H50V86H84M16 86V50H84V14"/>'),
     _symbol_picture('<path d="M4 46Q30 38 38 16H62Q70 38 96 46Z" fill="#5b6b78" stroke="#33404a" stroke-width="3"/><path d="M18 48V86H82V48Z" fill="#e9d3ad" stroke="#7a5532" stroke-width="3"/><path d="M10 90H90" stroke="#9a948a" stroke-width="6"/><circle cx="50" cy="67" r="15" fill="#fff8df" stroke="#b98a2e" stroke-width="2"/><path d="M42 59H50V75H58M42 75V67H58V59" fill="none" stroke="#9b6d12" stroke-width="3" stroke-linecap="butt" stroke-linejoin="miter"/>')),
    ("library", 1, "{図書館|としょかん}", "としょかん", "図書", "museum、school",
     "{開|ひら}いた{本|ほん}の{形|かたち}だよ。{本|ほん}を{借|か}りるところは、どこかな？",
     "{本|ほん}を{開|ひら}いた{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M49 30C40 16 24 14 7 22L18 82C32 74 46 76 56 88C64 74 80 68 94 72L83 14C68 10 55 16 49 30Z"/><path d="M49 30L56 88"/>', 6),
     _symbol_picture('<path d="M6 24Q30 12 50 26Q70 12 94 24V84Q70 72 50 86Q30 72 6 84Z" fill="#b5543c"/><path d="M11 24Q32 14 50 28V80Q32 68 11 78Z" fill="#fffdf3"/><path d="M89 24Q68 14 50 28V80Q68 68 89 78Z" fill="#fff8e2"/><path d="M19 34Q32 28 42 36M19 46Q32 40 42 48M19 58Q32 52 42 60M81 34Q68 28 58 36M81 46Q68 40 58 48M81 58Q68 52 58 60" fill="none" stroke="#9aa5ad" stroke-width="3"/>')),
    ("onsen", 1, "{温泉|おんせん}", "おんせん", "お風呂", "ta",
     "お{湯|ゆ}から{湯気|ゆげ}が{出|で}ている{形|かたち}だよ。あたたかいお{湯|ゆ}につかるところは、どこかな？",
     "お{湯|ゆ}がわく{湯|ゆ}つぼと、{湯気|ゆげ}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M24 50C0 62 8 90 50 90S100 62 76 50"/><path d="M31 66C22 52 40 44 31 28M50 66C38 46 62 34 50 10M69 66C60 52 78 44 69 28"/>', 7),
     _symbol_picture('<ellipse cx="50" cy="70" rx="44" ry="22" fill="#8a8f94"/><ellipse cx="50" cy="66" rx="35" ry="15" fill="#79c3d8"/><path d="M32 54C24 44 40 36 32 22M50 54C42 40 58 32 50 14M68 54C60 44 76 36 68 22" fill="none" stroke="#b9c7cf" stroke-width="6"/>')),
    ("ta", 1, "{田|た}（{田|た}んぼ）", "た。たんぼ", "田、た、田んぼ、水田、たんぼ、すいでん、他", "onsen、hatake",
     "いねをかり{取|と}ったあとに{残|のこ}る、くきの{形|かたち}だよ。お{米|こめ}を{育|そだ}てるところは、どこかな？",
     "いねをかり{取|と}ったあとに{残|のこ}る、くきの{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M36 24V76M64 24V76"/>', 10),
     _symbol_picture('<rect x="4" y="20" width="92" height="68" rx="6" fill="#b98f5c"/><path d="M4 42H96M4 66H96" stroke="#a27846" stroke-width="3"/><g stroke="#e8c75a" stroke-width="5"><path d="M20 28V38M28 28V38M50 28V38M58 28V38M78 28V38M86 28V38M14 50V62M22 50V62M44 50V62M52 50V62M74 50V62M82 50V62M20 72V84M28 72V84M50 72V84M58 72V84M78 72V84M86 72V84"/></g>')),
    ("keisatsu", 2, "{警察署|けいさつしょ}", "けいさつしょ", "警察、けいさつ、警察所", "koban、koukou",
     "{警棒|けいぼう}を2{本|ほん}{重|かさ}ねた{形|かたち}を、{丸|まる}でかこんでいるよ。おまわりさんがたくさんいる{大|おお}きな{建物|たてもの}は、{何|なに}かな？",
     "{交番|こうばん}の{記号|きごう}を{丸|まる}でかこんだ{形|かたち}です。{丸|まる}がつくほうが、{大|おお}きな{警察署|けいさつしょ}です。",
     _symbol_svg('<circle cx="50" cy="50" r="41"/><path d="M21 21L79 79M79 21L21 79"/>'),
     _symbol_picture('<circle cx="50" cy="50" r="46" fill="#fff8e2" stroke="#2f5d8a" stroke-width="5"/><g transform="translate(15 15) scale(.7)">' + _BATONS + '</g>')),
    ("koukou", 2, "{高等学校|こうとうがっこう}", "こうとうがっこう", "高校、こうこう", "school、keisatsu",
     "{漢字|かんじ}の「{文|ぶん}」を{丸|まる}でかこんだ{形|かたち}だよ。{中学校|ちゅうがっこう}の{次|つぎ}に{行|い}く{学校|がっこう}は、{何|なに}かな？",
     "{小|しょう}・{中学校|ちゅうがっこう}の「{文|ぶん}」を、{丸|まる}でかこんだ{記号|きごう}です。",
     _symbol_svg('<circle cx="50" cy="50" r="41"/><path d="M50 9V34M12 35H88M33 37L77 81M67 37L23 81"/>'),
     _symbol_picture('<circle cx="50" cy="50" r="45" fill="#fff" stroke="#c23a2b" stroke-width="5"/>' + _BUN.format(y=68, size=50))),
    ("city", 2, "{市役所|しやくしょ}", "しやくしょ", "役所、やくしょ、区役所、くやくしょ", "museum、rojin",
     "{丸|まる}が2つ{重|かさ}なっているね。{市|し}の{仕事|しごと}をする{建物|たてもの}は、{何|なに}かな？",
     "{二重|にじゅう}の{丸|まる}が{市役所|しやくしょ}です。{丸|まる}が1つだけなら、{町|まち}や{村|むら}の{役場|やくば}です。",
     _symbol_svg('<circle cx="50" cy="50" r="42"/><circle cx="50" cy="50" r="27" stroke-width="5"/>'),
     _symbol_picture('<path d="M50 24V4L68 10L50 16" fill="#d9432c" stroke="#6b5b4b" stroke-width="3"/><rect x="10" y="40" width="80" height="50" fill="#f0e2c6" stroke="#7a6850" stroke-width="3"/><rect x="36" y="24" width="28" height="66" fill="#f8efdc" stroke="#7a6850" stroke-width="3"/><g fill="#7fb0cc"><rect x="17" y="48" width="12" height="11"/><rect x="17" y="66" width="12" height="11"/><rect x="71" y="48" width="12" height="11"/><rect x="71" y="66" width="12" height="11"/><rect x="44" y="34" width="12" height="11"/><rect x="44" y="52" width="12" height="11"/></g><rect x="43" y="71" width="14" height="19" fill="#8a5a2b"/>')),
    ("museum", 2, "{博物館|はくぶつかん}", "はくぶつかん", "博物、美術館、びじゅつかん", "library、rojin",
     "{大|おお}きな{柱|はしら}がならんだ{建物|たてもの}の{形|かたち}だよ。{昔|むかし}の{道具|どうぐ}やめずらしいものを{見|み}るところは、どこかな？",
     "{博物館|はくぶつかん}や{美術館|びじゅつかん}の{建物|たてもの}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M10 38L50 12L90 38ZM17 38V88M39 38V88M61 38V88M83 38V88M6 89H94"/>', 7),
     _symbol_picture('<path d="M6 36L50 8L94 36Z" fill="#d9c7a3" stroke="#7a6850" stroke-width="3"/><rect x="12" y="36" width="76" height="50" fill="#8f7f68"/><g fill="#fbf4e2" stroke="#b7a684" stroke-width="2"><rect x="15" y="37" width="11" height="48"/><rect x="35" y="37" width="11" height="48"/><rect x="54" y="37" width="11" height="48"/><rect x="74" y="37" width="11" height="48"/></g><path d="M8 90H92" stroke="#b7a684" stroke-width="8"/>')),
    ("rojin", 2, "{老人|ろうじん}ホーム", "ろうじんほーむ", "老人", "museum、hospital",
     "{家|いえ}の{中|なか}に、つえがあるね。お{年寄|としよ}りがくらすところは、どこかな？",
     "{建物|たてもの}と、お{年寄|としよ}りが{使|つか}うつえの{形|かたち}です。{小学生|しょうがくせい}や{中学生|ちゅうがくせい}から{集|あつ}めたデザインをもとにしています。",
     _symbol_svg('<path d="M7 48L50 9L93 48M20 38V91M80 38V91M10 91H90M41 62V54a10 10 0 0 1 20 0V82"/>', 7),
     _symbol_picture('<path d="M18 44V90H82V44Z" fill="#fbe9cf" stroke="#7a5532" stroke-width="3"/><path d="M6 48L50 10L94 48" fill="#e08a5b" stroke="#a3532b" stroke-width="5"/><path d="M41 60V56a10 10 0 0 1 20 0V86" fill="none" stroke="#8a5a2b" stroke-width="6"/>')),
    ("toudai", 2, "{灯台|とうだい}", "とうだい", "東大", "windmill、hatsuden",
     "{真上|まうえ}から{見|み}た{明|あ}かりが、まわりを{照|て}らしている{形|かたち}だよ。{夜|よる}の{海|うみ}で{船|ふね}に{場所|ばしょ}を{知|し}らせるのは、{何|なに}かな？",
     "{真上|まうえ}から{見|み}た{明|あ}かりと、{四方八方|しほうはっぽう}に{光|ひかり}が{出|で}ているようすを{合|あ}わせた{記号|きごう}です。",
     _symbol_svg('<circle cx="50" cy="50" r="25"/><circle cx="50" cy="50" r="10" fill="#231815" stroke="none"/>' + _RAYS, 7),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#22436b"/><path d="M44 30L0 14V44ZM56 30L100 14V44Z" fill="#ffe27a"/><path d="M0 90Q12 82 25 90T50 90T75 90T100 90V100H0Z" fill="#4f8fc0"/><path d="M40 40H60L66 90H34Z" fill="#fff" stroke="#c9d3da" stroke-width="2"/><rect x="42" y="22" width="16" height="16" fill="#ffd23f"/><path d="M40 22L50 12L60 22Z" fill="#d9432c"/><path d="M37 40H63" stroke="#d9432c" stroke-width="4"/>')),
    ("windmill", 2, "{風車|ふうしゃ}", "ふうしゃ", "かざぐるま、風力発電、風者", "toudai、hatsuden",
     "はねが3{枚|まい}あって、{高|たか}い{柱|はしら}の{上|うえ}で{回|まわ}るよ。{風|かぜ}で{電気|でんき}をつくるものは、{何|なに}かな？",
     "{風|かぜ}の{力|ちから}で{電気|でんき}をつくる{風車|ふうしゃ}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<circle cx="50" cy="40" r="15"/><path d="M46 25L41 4M64 44L88 52M39 50L23 66M50 55V93M32 93H68"/>', 7),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#cfe8f5"/><path d="M0 88Q50 76 100 88V100H0Z" fill="#8bb174"/><path d="M48 40H52L55 88H45Z" fill="#fff" stroke="#9fb0ba" stroke-width="2"/><g fill="#fff" stroke="#9fb0ba" stroke-width="2"><path d="M50 40L44 6L52 8Z"/><path d="M50 40L84 52L79 58Z"/><path d="M50 40L24 66L20 59Z"/></g><circle cx="50" cy="40" r="5" fill="#7f919c"/>')),
    ("hatsuden", 2, "{発電所|はつでんしょ}", "はつでんしょ", "発電、はつでん、変電所", "windmill、toudai",
     "{歯車|はぐるま}に、{電気|でんき}の{通|とお}り{道|みち}がついた{形|かたち}だよ。{電気|でんき}をつくるところは、どこかな？",
     "{電気|でんき}をつくる{機械|きかい}を、{歯車|はぐるま}と{電気|でんき}の{通|とお}り{道|みち}の{形|かたち}で{表|あらわ}した{記号|きごう}といわれています。",
     _symbol_svg('<circle cx="50" cy="50" r="21"/>' + _TEETH + '<path d="M29 50H6V88M71 50H94V12"/>', 7),
     _symbol_picture('<g stroke="#6d7b88" stroke-width="11" stroke-linecap="butt">' + _TEETH + '</g><circle cx="50" cy="50" r="24" fill="#9aa8b3" stroke="#6d7b88" stroke-width="4"/><path d="M26 50H6V90M74 50H94V10" fill="none" stroke="#d9772b" stroke-width="5"/><path d="M54 32L40 53H50L45 69L61 46H51Z" fill="#ffd23f" stroke="#a87a00" stroke-width="2"/>')),
    ("shiro", 2, "{城跡|しろあと}", "しろあと", "城、しろ、お城、城址、白あと、城後", "museum、shrine",
     "なわで{形|かたち}を{決|き}めた、{城|しろ}の{土地|とち}の{形|かたち}だよ。{昔|むかし}お{殿様|とのさま}のお{城|しろ}があったところは、{何|なに}かな？",
     "{城|しろ}をつくるときに、なわを{張|は}って{決|き}めた{土地|とち}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M10 88V42H33V16H67V42H90V88"/>', 9),
     _symbol_picture('<rect x="2" y="2" width="96" height="96" rx="8" fill="#b9cf9a"/><path d="M14 90V44H34V18H66V44H86V90Z" fill="#dcc596"/><path d="M14 90V44H34V18H66V44H86V90" fill="none" stroke="#fff4cf" stroke-width="4" stroke-dasharray="6 5"/><g stroke="#7a4f27" stroke-width="7"><path d="M14 42V47M34 42V47M34 16V21M66 16V21M66 42V47M86 42V47M14 87V92M86 87V92"/></g>')),
    ("hatake", 2, "{畑|はたけ}", "はたけ", "畑、野菜畑", "ta、cha、kaju",
     "{芽|め}が{出|で}たばかりの、2{枚|まい}の{葉|は}の{形|かたち}だよ。{野菜|やさい}を{育|そだ}てるところは、どこかな？",
     "{芽|め}が{出|で}たばかりの「ふた{葉|ば}」の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M20 36L50 66L80 36"/>', 9),
     _symbol_picture('<path d="M4 74Q50 62 96 74V96H4Z" fill="#9a6b3f"/><path d="M50 72V48" stroke="#5d9a3c" stroke-width="6"/><path d="M50 50Q44 20 12 20Q16 50 50 50ZM50 50Q56 20 88 20Q84 50 50 50Z" fill="#7cbf52" stroke="#4c8230" stroke-width="3"/>')),
    ("kaju", 2, "{果樹園|かじゅえん}", "かじゅえん", "果物畑、くだものばたけ", "hatake、cha",
     "りんごやなしの{実|み}を、{横|よこ}から{見|み}た{形|かたち}だよ。{果物|くだもの}の{木|き}を{育|そだ}てるところは、どこかな？",
     "りんごやなしなどの{実|み}を、{横|よこ}から{見|み}た{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<circle cx="50" cy="60" r="25"/><path d="M50 35V10"/>', 9),
     _symbol_picture('<path d="M50 34Q48 18 54 8" fill="none" stroke="#7a4f27" stroke-width="6"/><path d="M54 24Q66 6 84 14Q76 30 54 24Z" fill="#7cbf52"/><path d="M50 34C36 22 12 30 12 56C12 78 32 94 50 88C68 94 88 78 88 56C88 30 64 22 50 34Z" fill="#dd4433" stroke="#9c2419" stroke-width="3"/><path d="M26 46Q22 56 26 66" stroke="#ffb3a6" stroke-width="5" fill="none"/>')),
    ("cha", 2, "{茶畑|ちゃばたけ}", "ちゃばたけ", "お茶畑、おちゃばたけ、お茶、茶", "hatake、kaju",
     "お{茶|ちゃ}の{実|み}を{半分|はんぶん}に{切|き}ると{見|み}える、3つの{丸|まる}だよ。{緑茶|りょくちゃ}の{葉|は}を{育|そだ}てるところは、どこかな？",
     "お{茶|ちゃ}の{実|み}を、{半分|はんぶん}に{切|き}ったときに{見|み}える{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<g fill="#231815" stroke="none"><circle cx="50" cy="28" r="11"/><circle cx="25" cy="72" r="11"/><circle cx="75" cy="72" r="11"/></g>'),
     _symbol_picture('<path d="M50 6C72 6 74 30 86 50C98 72 84 94 62 88Q50 84 38 88C16 94 2 72 14 50C26 30 28 6 50 6Z" fill="#8aa657" stroke="#566d2e" stroke-width="4"/><g fill="#6b4423" stroke="#f1e3bb" stroke-width="4"><circle cx="50" cy="30" r="14"/><circle cx="32" cy="66" r="14"/><circle cx="68" cy="66" r="14"/></g>')),
    ("kouyou", 2, "{広葉樹林|こうようじゅりん}", "こうようじゅりん", "広葉樹、こうようじゅ、紅葉樹林、紅葉樹", "shinyou",
     "{丸|まる}くしげった{木|き}を、{横|よこ}から{見|み}た{形|かたち}だよ。{広|ひろ}くて{平|たい}らな{葉|は}の{木|き}の{林|はやし}は、{何|なに}かな？",
     "{丸|まる}くしげった{広葉樹|こうようじゅ}を、{横|よこ}から{見|み}た{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<circle cx="46" cy="46" r="27"/><path d="M46 73H90"/>', 8),
     _symbol_picture('<path d="M4 92H96" stroke="#8bb174" stroke-width="8"/><path d="M44 90L46 56H54L56 90Z" fill="#8a5a2b"/><circle cx="50" cy="38" r="31" fill="#6cad4c"/><circle cx="32" cy="48" r="17" fill="#79bb58"/><circle cx="68" cy="48" r="17" fill="#5f9e41"/>')),
    ("shinyou", 2, "{針葉樹林|しんようじゅりん}", "しんようじゅりん", "針葉樹、しんようじゅ、信用樹林", "kouyou",
     "{先|さき}がとがった、すぎの{木|き}を{横|よこ}から{見|み}た{形|かたち}だよ。{針|はり}のように{細|ほそ}い{葉|は}の{木|き}の{林|はやし}は、{何|なに}かな？",
     "すぎの{木|き}を、{横|よこ}から{見|み}た{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M27 90L50 14L73 90M54 90H92"/>', 8),
     _symbol_picture('<path d="M4 92H96" stroke="#8bb174" stroke-width="8"/><rect x="45" y="74" width="10" height="16" fill="#8a5a2b"/><path d="M50 4L68 34H60L76 56H66L84 78H16L34 56H24L40 34H32Z" fill="#2f7d4f" stroke="#1f5c38" stroke-width="2"/>')),
)}


_ANCHOR = '<path d="M50 {top}V88M12 66C20 82 34 90 50 90S80 82 88 66"/><path d="M4 56L22 64L8 76ZM96 56L78 64L92 76Z" fill="#231815" stroke="none"/>'
_ROCK = '<path d="M20 50a13 13 0 0 1 14-18a14 14 0 0 1 24-4a14 14 0 0 1 22 12a13 13 0 0 1 2 22a14 14 0 0 1-20 14a14 14 0 0 1-24 2a14 14 0 0 1-18-14a10 10 0 0 1 0-14Z"/>'

# 身近な10個・次の14個のあとに出る記号（step 3・4）。step 4 は測量の点など、少しむずかしいもの。
SYMBOLS.update({row[0]: dict(zip(("step", "name", "reading", "forms", "near", "hint", "origin", "svg", "picture"), row[1:])) for row in (
    ("yakuba", 3, "{町村役場|ちょうそんやくば}", "ちょうそんやくば", "役場、やくば、町役場、村役場", "city、kankou",
     "{丸|まる}が1つだけだよ。{町|まち}や{村|むら}の{仕事|しごと}をする{建物|たてもの}は、{何|なに}かな？",
     "{丸|まる}が1つなら{町|まち}や{村|むら}の{役場|やくば}、2つ{重|かさ}なっていたら{市役所|しやくしょ}です。",
     _symbol_svg('<circle cx="50" cy="50" r="41"/>'),
     _symbol_picture('<path d="M0 92H100" stroke="#8bb174" stroke-width="8"/><path d="M8 46L50 24L92 46Z" fill="#7d8f9b" stroke="#54636d" stroke-width="3"/><rect x="14" y="46" width="72" height="42" fill="#f3e6cb" stroke="#7a6850" stroke-width="3"/><g fill="#7fb0cc"><rect x="21" y="55" width="14" height="13"/><rect x="65" y="55" width="14" height="13"/></g><rect x="42" y="60" width="16" height="28" fill="#8a5a2b"/>')),
    ("kankou", 3, "{官公署|かんこうしょ}", "かんこうしょ", "役所、国の役所、官庁", "saiban、zeimu",
     "{漢字|かんじ}の「{公|こう}」の{古|ふる}い{形|かたち}をもとにしているよ。{国|くに}の{仕事|しごと}をする{役所|やくしょ}のことを、{何|なん}というかな？",
     "{漢字|かんじ}の「{公|こう}」の{古|ふる}い{形|かたち}を{図|ず}にした{記号|きごう}といわれています。{国|くに}の{役所|やくしょ}などを{表|あらわ}します。",
     _symbol_svg('<circle cx="50" cy="66" r="24"/><path d="M50 8V42"/><g fill="#231815" stroke="none"><circle cx="26" cy="22" r="7"/><circle cx="74" cy="22" r="7"/></g>'),
     _symbol_picture('<path d="M50 20V2" stroke="#6b5b4b" stroke-width="3"/><path d="M51 3H72V15H51Z" fill="#fff" stroke="#b7b7b7" stroke-width="2"/><circle cx="61" cy="9" r="4" fill="#d9322b"/><rect x="8" y="20" width="84" height="70" fill="#dfe5ea" stroke="#7a8791" stroke-width="3"/><g fill="#6f9dbb"><rect x="15" y="28" width="70" height="8"/><rect x="15" y="42" width="70" height="8"/><rect x="15" y="56" width="70" height="8"/></g><rect x="40" y="70" width="20" height="20" fill="#54636d"/>')),
    ("saiban", 3, "{裁判所|さいばんしょ}", "さいばんしょ", "裁判、さいばん", "zeimu、kankou",
     "{昔|むかし}、{裁判|さいばん}で{決|き}まったことを{知|し}らせた、{立|た}て{札|ふだ}の{形|かたち}だよ。もめごとやつみを{法律|ほうりつ}で{決|き}めるところは、どこかな？",
     "{昔|むかし}、{裁判|さいばん}の{内容|ないよう}を{知|し}らせた{立|た}て{札|ふだ}の{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M50 14L86 66H14ZM50 66V94"/>'),
     _symbol_picture('<path d="M50 40V96" stroke="#8a5a2b" stroke-width="8"/><rect x="16" y="26" width="68" height="40" fill="#f0d9ac" stroke="#8a5a2b" stroke-width="4"/><path d="M8 28L50 6L92 28" fill="none" stroke="#6b4423" stroke-width="7"/><path d="M28 34V58M40 34V54M52 34V58M64 34V50M74 34V56" stroke="#3a2a22" stroke-width="3"/>')),
    ("zeimu", 3, "{税務署|ぜいむしょ}", "ぜいむしょ", "税務所、ぜいむ", "saiban、kankou",
     "そろばんの{玉|たま}の{形|かたち}だよ。{税金|ぜいきん}の{仕事|しごと}をするところは、どこかな？",
     "そろばんの{玉|たま}と、{玉|たま}を{通|とお}すじくの{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M8 50L50 28L92 50L50 72ZM50 28V6M50 72V94"/>'),
     _symbol_picture('<rect x="4" y="10" width="92" height="80" rx="4" fill="none" stroke="#6b4423" stroke-width="7"/><path d="M4 34H96" stroke="#6b4423" stroke-width="5"/><path d="M28 12V88M50 12V88M72 12V88" stroke="#a5713c" stroke-width="3"/><g fill="#c98f4d" stroke="#6b4423" stroke-width="2"><path d="M16 23L28 16L40 23L28 30Z"/><path d="M38 23L50 16L62 23L50 30Z"/><path d="M60 23L72 16L84 23L72 30Z"/><path d="M16 66L28 59L40 66L28 73ZM16 80L28 73L40 80L28 87Z"/><path d="M38 80L50 73L62 80L50 87Z"/><path d="M60 52L72 45L84 52L72 59ZM60 66L72 59L84 66L72 73ZM60 80L72 73L84 80L72 87Z"/></g>')),
    ("hoken", 3, "{保健所|ほけんじょ}", "ほけんじょ", "保険所、ほけんしょ、保健、保険", "hospital、keisatsu",
     "{丸|まる}の{中|なか}に{十字|じゅうじ}があるね。{町|まち}のみんなが{病気|びょうき}にならないように{仕事|しごと}をするところは、どこかな？",
     "{丸|まる}の{中|なか}に{十字|じゅうじ}がある{記号|きごう}です。{病院|びょういん}は、たての{形|かたち}の{中|なか}に{十字|じゅうじ}があります。",
     _symbol_svg('<circle cx="50" cy="50" r="41" stroke-width="5"/><path d="M50 22V78M22 50H78"/>'),
     _symbol_picture('<rect x="12" y="28" width="76" height="60" fill="#f4f7f5" stroke="#7a8791" stroke-width="3"/><path d="M6 28H94" stroke="#7fa893" stroke-width="8"/><circle cx="50" cy="50" r="13" fill="#2f7d5b"/><path d="M50 42V58M42 50H58" stroke="#fff" stroke-width="5"/><rect x="42" y="68" width="16" height="20" fill="#7fb0cc"/><rect x="18" y="40" width="13" height="12" fill="#7fb0cc"/><rect x="69" y="40" width="13" height="12" fill="#7fb0cc"/>')),
    ("entotsu", 3, "{煙突|えんとつ}", "えんとつ", "円突", "denpa、kinenhi",
     "{高|たか}いつつから、けむりが{出|で}ているよ。{何|なに}かな？",
     "えんとつと、そのかげと、けむりを{合|あ}わせた{記号|きごう}です。{大|おお}きなえんとつを{表|あらわ}します。",
     _symbol_svg('<path d="M28 40V92M52 40V92M24 40H56M24 92H74"/><path d="M36 28H56M48 18H70M62 8H88" stroke-width="6"/>', 7),
     _symbol_picture('<path d="M34 92L39 34H57L62 92Z" fill="#e6ddd2" stroke="#8c7f70" stroke-width="3"/><path d="M37 52H59M36 68H60" stroke="#d9432c" stroke-width="8" stroke-linecap="butt"/><g fill="#c3cbd1"><circle cx="54" cy="24" r="9"/><circle cx="68" cy="17" r="11"/><circle cx="85" cy="11" r="10"/></g><path d="M6 94H94" stroke="#8bb174" stroke-width="7"/>')),
    ("denpa", 3, "{電波塔|でんぱとう}", "でんぱとう", "アンテナ、電波", "entotsu、toudai",
     "アンテナから、ギザギザの{電波|でんぱ}が{出|で}ているよ。テレビやラジオの{電波|でんぱ}を{送|おく}るものは、{何|なに}かな？",
     "アンテナと、{電波|でんぱ}の{波|なみ}の{形|かたち}を{合|あ}わせた{記号|きごう}です。",
     _symbol_svg('<circle cx="36" cy="72" r="20"/><path d="M36 52V8L54 28L68 12L78 26L94 6"/>', 7),
     _symbol_picture('<path d="M50 22L28 92M50 22L72 92M42 48H58M36 66H64M31 82H69M42 48L64 66M58 48L36 66M36 66L69 82M64 66L31 82" fill="none" stroke="#d9552b" stroke-width="4"/><circle cx="50" cy="18" r="5" fill="#d9432c"/><path d="M36 28A18 18 0 0 1 36 6M26 34A30 30 0 0 1 26 2M64 28A18 18 0 0 0 64 6M74 34A30 30 0 0 0 74 2" fill="none" stroke="#3b82b8" stroke-width="4"/>')),
    ("kinenhi", 3, "{記念碑|きねんひ}", "きねんひ", "記念日、石碑", "denshou、bochi",
     "{石|いし}でできた「ひ」を、{正面|しょうめん}から{見|み}た{形|かたち}だよ。{大切|たいせつ}なできごとや{人|ひと}をわすれないために{建|た}てるものは、{何|なに}かな？",
     "{石|いし}でできた{記念碑|きねんひ}を{正面|しょうめん}から{見|み}た{形|かたち}と、そのかげからできた{記号|きごう}です。",
     _symbol_svg('<path d="M34 86V38a16 18 0 0 1 32 0V86M30 87H84"/>'),
     _symbol_picture('<path d="M0 94H100" stroke="#8bb174" stroke-width="8"/><rect x="18" y="76" width="64" height="14" fill="#8d959b"/><path d="M30 76V34a20 22 0 0 1 40 0V76Z" fill="#b4bbc0" stroke="#737c83" stroke-width="3"/><path d="M41 38H59M41 48H59M41 58H59" stroke="#737c83" stroke-width="4"/>')),
    ("denshou", 3, "{自然災害|しぜんさいがい}{伝承碑|でんしょうひ}", "しぜんさいがい、でんしょうひ", "伝承碑、でんしょうひ、自然災害伝承碑、しぜんさいがいでんしょうひ、自然災害", "kinenhi、bochi",
     "{記念碑|きねんひ}の{中|なか}に、たての{線|せん}があるよ。{昔|むかし}の{津波|つなみ}や{洪水|こうずい}を{今|いま}に{伝|つた}えるものは、{何|なに}かな？",
     "{記念碑|きねんひ}の{記号|きごう}に、{書|か}かれた{文字|もじ}を{表|あらわ}すたての{線|せん}をたした{形|かたち}です。{昔|むかし}の{災害|さいがい}を{伝|つた}えます。",
     _symbol_svg('<path d="M30 88V34a20 22 0 0 1 40 0V88M26 89H88"/><path d="M50 40V74" stroke-width="6"/>', 9),
     _symbol_picture('<path d="M0 94Q12 78 25 90T50 90T75 90T100 88V100H0Z" fill="#4f8fc0"/><path d="M32 82V30a18 20 0 0 1 36 0V82Z" fill="#b4bbc0" stroke="#737c83" stroke-width="3"/><path d="M50 26V70" stroke="#4d555b" stroke-width="5"/><path d="M2 60Q10 34 26 46Q18 48 20 60Z" fill="#7db4dc"/>')),
    ("chikurin", 3, "{竹林|ちくりん}", "ちくりん", "竹やぶ、たけやぶ、竹、たけばやし", "sasa、arechi",
     "{竹|たけ}が{生|は}えているようすと、そのかげだよ。{竹|たけ}がたくさん{生|は}えているところを、{何|なん}というかな？",
     "{竹|たけ}が{生|は}えているようすと、そのかげからできた{記号|きごう}です。",
     _symbol_svg('<path d="M48 12V88H86M34 20L12 42M62 20L86 42"/>', 8),
     _symbol_picture('<path d="M0 94H100" stroke="#8bb174" stroke-width="8"/><g stroke="#5f9e41" stroke-width="9" stroke-linecap="butt"><path d="M26 92V6M52 92V2M78 92V10"/></g><path d="M20 30H32M20 56H32M46 24H58M46 50H58M46 74H58M72 36H84M72 62H84" stroke="#3f7a28" stroke-width="3"/><g fill="#7cbf52"><path d="M30 22Q42 16 46 28Q36 32 30 22ZM56 40Q68 34 72 46Q62 50 56 40ZM22 44Q10 38 6 50Q16 54 22 44ZM82 24Q92 18 98 28Q88 34 82 24Z"/></g>')),
    ("arechi", 3, "{荒地|あれち}", "あれち", "荒れ地、荒れた土地", "sasa、ta",
     "ざっ{草|そう}が{生|は}えているようすだよ。{田|た}や{畑|はたけ}に{使|つか}われていない{土地|とち}を、{何|なん}というかな？",
     "ざっ{草|そう}が{生|は}えているようすからできた{記号|きごう}です。",
     _symbol_svg('<path d="M24 46V80M50 22V80M76 46V80"/>', 10),
     _symbol_picture('<path d="M0 90H100" stroke="#a5865a" stroke-width="14"/><g fill="none" stroke="#7f9a3c" stroke-width="5"><path d="M22 84Q22 60 10 46M24 84Q26 58 26 40M26 84Q32 62 42 52M66 84Q64 52 52 34M68 84Q70 48 70 24M70 84Q78 56 92 42"/></g>')),
    ("kouwan", 3, "{港湾|こうわん}", "こうわん", "港、みなと、紅湾", "gyokou、toudai",
     "{大|おお}きな{船|ふね}のいかりの{形|かたち}だよ。{大|おお}きな{船|ふね}が{出入|でい}りするところを、{何|なん}というかな？",
     "{大|おお}きな{船|ふね}の「いかり」の{形|かたち}からできた{記号|きごう}です。{上|うえ}の{丸|まる}は、{中|なか}が{白|しろ}です。",
     _symbol_svg('<circle cx="50" cy="16" r="10"/><path d="M34 37H66"/>' + _ANCHOR.format(top=26), 7),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#cfe8f5"/><path d="M0 74Q12 66 25 74T50 74T75 74T100 74V100H0Z" fill="#4f8fc0"/><path d="M8 54H92L82 78H20Z" fill="#c23a2b"/><rect x="60" y="30" width="20" height="24" fill="#fff" stroke="#9fb0ba" stroke-width="2"/><g stroke="#54636d" stroke-width="2"><rect x="18" y="42" width="12" height="12" fill="#e0a83c"/><rect x="31" y="42" width="12" height="12" fill="#5d9a7a"/><rect x="44" y="42" width="12" height="12" fill="#5b88b8"/><rect x="24" y="30" width="12" height="12" fill="#5b88b8"/><rect x="37" y="30" width="12" height="12" fill="#e0a83c"/></g>')),
    ("gyokou", 3, "{漁港|ぎょこう}", "ぎょこう", "港、みなと、漁業の港", "kouwan、toudai",
     "いかりの{上|うえ}に、{黒|くろ}い{丸|まる}があるよ。{魚|さかな}をとる{船|ふね}が{集|あつ}まる{港|みなと}を、{何|なん}というかな？",
     "{魚|さかな}をとる{船|ふね}の{港|みなと}です。いかりの{上|うえ}が{黒|くろ}い{丸|まる}なら{漁港|ぎょこう}、{白|しろ}い{丸|まる}なら{港湾|こうわん}です。",
     _symbol_svg('<circle cx="50" cy="16" r="12" fill="#231815" stroke="none"/>' + _ANCHOR.format(top=20), 7),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#cfe8f5"/><path d="M0 66Q12 58 25 66T50 66T75 66T100 66V100H0Z" fill="#4f8fc0"/><path d="M12 48H88L76 68H24Z" fill="#fff" stroke="#3b6f98" stroke-width="3"/><path d="M50 48V14M50 16L74 44" stroke="#8a5a2b" stroke-width="4"/><rect x="26" y="34" width="16" height="14" fill="#e0a83c"/><path d="M30 84Q44 72 60 84L72 76V92L60 84Q44 96 30 84Z" fill="#c9d3da"/><circle cx="38" cy="83" r="2" fill="#33404a"/>')),
    ("bochi", 3, "{墓地|ぼち}", "ぼち", "お墓、墓、はか、おはか", "kinenhi、shiseki",
     "お{墓|はか}を{横|よこ}から{見|み}た{形|かたち}だよ。お{墓|はか}があるところを、{何|なん}というかな？",
     "お{墓|はか}を{横|よこ}から{見|み}た{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M50 20V78M20 79H80"/>', 9),
     _symbol_picture('<path d="M0 94H100" stroke="#8bb174" stroke-width="8"/><rect x="16" y="76" width="68" height="14" fill="#7f888e"/><rect x="26" y="62" width="48" height="14" fill="#99a2a8"/><rect x="36" y="16" width="28" height="46" fill="#b4bbc0" stroke="#737c83" stroke-width="2"/><path d="M50 24V54" stroke="#737c83" stroke-width="4"/><path d="M22 62V48M78 62V48" stroke="#5f9e41" stroke-width="4"/><circle cx="22" cy="45" r="6" fill="#e58aa5"/><circle cx="78" cy="45" r="6" fill="#f0c94a"/>')),
    ("shiseki", 3, "{史跡|しせき}・{名勝|めいしょう}・{天然|てんねん}{記念物|きねんぶつ}", "しせき、めいしょう、てんねんきねんぶつ", "史跡、しせき、名勝、めいしょう、天然記念物、てんねんきねんぶつ、史跡名勝天然記念物", "cha、shiro",
     "3つの{黒|くろ}い{丸|まる}だよ。{国|くに}が{守|まも}ると{決|き}めた、{昔|むかし}のあとや{美|うつく}しい{景色|けしき}は、{何|なに}かな？",
     "{法律|ほうりつ}で{守|まも}ると{決|き}められた、{昔|むかし}のあとや{美|うつく}しい{景色|けしき}、めずらしい{生|い}き{物|もの}などの{場所|ばしょ}です。",
     _symbol_svg('<g fill="#231815" stroke="none"><circle cx="50" cy="26" r="14"/><circle cx="20" cy="76" r="14"/><circle cx="80" cy="76" r="14"/></g>'),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#e8f2dc"/><path d="M0 60L24 26L42 50L56 34L100 72V100H0Z" fill="#9fbf83"/><path d="M50 50L22 82H78Z" fill="#c79a63" stroke="#7a5532" stroke-width="3"/><path d="M50 82V64" stroke="#5a3a1f" stroke-width="10" stroke-linecap="butt"/><path d="M0 90H100" stroke="#8bb174" stroke-width="16"/>')),
    ("funka", 3, "{噴火口|ふんかこう}・{噴気口|ふんきこう}", "ふんかこう、ふんきこう", "噴火口、ふんかこう、噴気口、ふんきこう、火口、かこう、火山、噴火、噴火口噴気口", "onsen、entotsu",
     "{火山|かざん}の{穴|あな}から、けむりが{出|で}ているよ。{何|なに}かな？",
     "{火山|かざん}の{火口|かこう}と、そこから{立|た}ちのぼるけむりの{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M24 58C-2 68 12 92 50 92S102 68 76 58"/><path d="M34 76H70M32 62H64M40 48H70M48 34H80M56 20H92" stroke-width="6" />', 7),
     _symbol_picture('<path d="M4 92L36 40H64L96 92Z" fill="#8a6a55" stroke="#5d4435" stroke-width="3"/><path d="M36 40Q50 50 64 40L60 54L54 48L48 62L42 48Z" fill="#e8562b"/><g fill="#a9b2b8"><circle cx="50" cy="28" r="10"/><circle cx="62" cy="18" r="12"/><circle cx="80" cy="12" r="11"/><circle cx="44" cy="16" r="9"/></g>')),
    ("sankaku", 4, "{三角点|さんかくてん}", "さんかくてん", "三角", "suijun、denshi",
     "{三角|さんかく}の{中|なか}に、{点|てん}があるよ。{山|やま}の{上|うえ}などにあって、{場所|ばしょ}を{正|ただ}しくはかるための{点|てん}は、{何|なに}かな？",
     "{場所|ばしょ}を{正|ただ}しくはかるための{点|てん}です。{山|やま}の{上|うえ}など、{見晴|みは}らしのよいところに{多|おお}くあります。",
     _symbol_svg('<path d="M50 14L90 84H10Z"/><circle cx="50" cy="60" r="9" fill="#231815" stroke="none"/>'),
     _symbol_picture('<path d="M0 96L50 48L100 96Z" fill="#8bb174"/><rect x="36" y="30" width="28" height="42" fill="#c3cbd1" stroke="#737c83" stroke-width="3"/><path d="M36 30L46 22H74L64 30Z" fill="#dfe5ea" stroke="#737c83" stroke-width="2"/><path d="M64 30L74 22V62L64 72Z" fill="#99a2a8"/><path d="M51 26H60M55 23V29" stroke="#4d555b" stroke-width="2"/>')),
    ("suijun", 4, "{水準点|すいじゅんてん}", "すいじゅんてん", "水準、すいじゅん", "sankaku、denshi",
     "{四角|しかく}の{中|なか}に、{点|てん}があるよ。{土地|とち}の{高|たか}さをはかるための{点|てん}は、{何|なに}かな？",
     "{土地|とち}の{高|たか}さを{正|ただ}しくはかるための{点|てん}です。",
     _symbol_svg('<path d="M18 18H82V82H18Z"/><circle cx="50" cy="50" r="10" fill="#231815" stroke="none"/>'),
     _symbol_picture('<path d="M0 88H100" stroke="#a5865a" stroke-width="16"/><rect x="26" y="52" width="48" height="30" fill="#c3cbd1" stroke="#737c83" stroke-width="3"/><path d="M34 52a16 14 0 0 1 32 0Z" fill="#99a2a8" stroke="#737c83" stroke-width="2"/><path d="M88 10V80M80 14H88M83 26H88M80 38H88M83 50H88M80 62H88" stroke="#d9552b" stroke-width="3"/>')),
    ("denshi", 4, "{電子|でんし}{基準点|きじゅんてん}", "でんしきじゅんてん", "基準点、きじゅんてん", "sankaku、denpa",
     "{三角点|さんかくてん}の{上|うえ}に、アンテナがついているよ。{人工|じんこう}{衛星|えいせい}の{電波|でんぱ}で{場所|ばしょ}をはかるものは、{何|なに}かな？",
     "{三角点|さんかくてん}と{電波塔|でんぱとう}の{記号|きごう}を{合|あ}わせた{形|かたち}です。{人工|じんこう}{衛星|えいせい}の{電波|でんぱ}を{受|う}けて、{場所|ばしょ}をはかります。",
     _symbol_svg('<path d="M46 42L78 92H14Z"/><circle cx="46" cy="74" r="7" fill="#231815" stroke="none"/><path d="M46 42V8L60 24L70 10L78 22L92 4"/>', 7),
     _symbol_picture('<path d="M0 94H100" stroke="#8bb174" stroke-width="8"/><path d="M44 90L46 38H56L58 90Z" fill="#dfe5ea" stroke="#8a96a0" stroke-width="3"/><path d="M36 38a15 13 0 0 1 30 0Z" fill="#fff" stroke="#8a96a0" stroke-width="3"/><path d="M78 12L90 20L82 32L70 24Z" fill="#e0a83c"/><path d="M72 6L78 12M88 32L96 38" stroke="#3b82b8" stroke-width="7"/><path d="M68 32L62 40" stroke="#3b82b8" stroke-width="3" stroke-dasharray="4 5"/>')),
    ("koutou", 4, "{高塔|こうとう}", "こうとう", "高い塔、塔、タワー", "denpa、yusei",
     "{足|あし}が4{本|ほん}ある{高|たか}いタワーを、{真上|まうえ}から{見|み}た{形|かたち}だよ。{高|たか}い{塔|とう}のことを、{何|なん}というかな？",
     "4{本|ほん}の{足|あし}で{立|た}つ{東京|とうきょう}タワーを、{真上|まうえ}から{見|み}た{形|かたち}からできた{記号|きごう}です。",
     _symbol_svg('<path d="M28 28H72V72H28ZM28 28L10 10M72 28L90 10M28 72L10 90M72 72L90 90"/>'),
     _symbol_picture('<path d="M0 94H100" stroke="#8bb174" stroke-width="8"/><path d="M50 4V20M50 18L26 92M50 18L74 92M44 38H56M38 58H62M33 74H67M44 38L62 58M56 38L38 58M38 58L67 74M62 58L33 74" fill="none" stroke="#e0562b" stroke-width="4"/><rect x="38" y="52" width="24" height="8" fill="#fff" stroke="#8a96a0" stroke-width="2"/>')),
    ("yusei", 4, "{油井|ゆせい}・ガス{井|せい}", "ゆせい、がすせい", "油井、ゆせい、ガス井、がすせい、油井ガス井、井戸", "koutou、saikou",
     "「{井|い}」という{漢字|かんじ}に{似|に}ているね。{石油|せきゆ}やガスをくみ{上|あ}げる{井戸|いど}は、{何|なに}かな？",
     "{石油|せきゆ}やガスを、{地面|じめん}の{下|した}からくみ{上|あ}げている{井戸|いど}です。{漢字|かんじ}の「{井|い}」に{似|に}た{形|かたち}です。",
     _symbol_svg('<path d="M32 10V90M68 10V90M10 32H90M10 68H90"/>', 9),
     _symbol_picture('<path d="M0 92H100" stroke="#a5865a" stroke-width="10"/><path d="M30 86L46 36L62 86M22 30L84 44" fill="none" stroke="#4d6b85" stroke-width="6"/><path d="M80 34Q96 42 86 56Q76 52 80 34Z" fill="#d9552b"/><path d="M84 56V86" stroke="#54636d" stroke-width="4"/><rect x="10" y="26" width="18" height="16" fill="#54636d"/>')),
    ("saikou", 4, "{採鉱地|さいこうち}", "さいこうち", "鉱山、こうざん、採鉱", "yusei、koban",
     "2{本|ほん}の{道具|どうぐ}が{重|かさ}なっているよ。{山|やま}から{鉄|てつ}や{石|いし}などをほり{出|だ}しているところを、{何|なん}というかな？",
     "{鉱物|こうぶつ}をほり{出|だ}しているところです。{交差|こうさ}した{道具|どうぐ}の{形|かたち}をしています。",
     _symbol_svg('<path d="M14 90L78 22M86 90L22 22"/><g fill="#231815" stroke="none"><path d="M62 14L74 4L94 26L96 44L82 36L78 40Z"/><path d="M38 14L26 4L6 26L4 44L18 36L22 40Z"/></g>'),
     _symbol_picture('<path d="M0 96L30 58L52 82L74 52L100 96Z" fill="#8a7a6b"/><g stroke="#8a5a2b" stroke-width="7"><path d="M22 84L68 22M78 84L32 22"/></g><g fill="none" stroke="#6d7b88" stroke-width="8"><path d="M48 14Q70 14 84 36M52 14Q30 14 16 36"/></g><g fill="#f0c94a"><circle cx="50" cy="88" r="5"/><circle cx="34" cy="92" r="4"/><circle cx="66" cy="92" r="4"/></g>')),
    ("sasa", 4, "{笹地|ささち}", "ささち", "笹、ささ、佐々地", "chikurin、arechi",
     "{竹林|ちくりん}に{似|に}ているけれど、かげがないよ。ささがいっぱい{生|は}えているところを、{何|なん}というかな？",
     "ささがすきまなく{生|は}えているところです。{竹林|ちくりん}と{似|に}ていますが、{下|した}の{横|よこ}の{線|せん}がありません。",
     _symbol_svg('<path d="M50 46V88M36 16L14 38M64 16L86 38"/>', 9),
     _symbol_picture('<path d="M0 92H100" stroke="#a5865a" stroke-width="10"/><path d="M50 88V40M26 88V58M74 88V58" stroke="#5f9e41" stroke-width="4"/><g fill="#7cbf52" stroke="#4c8230" stroke-width="2"><path d="M50 42Q34 34 20 10Q46 14 50 42ZM50 42Q66 34 80 10Q54 14 50 42ZM50 46Q46 24 50 4Q56 24 50 46Z"/><path d="M26 62Q14 58 6 42Q24 44 26 62ZM26 62Q36 56 40 42Q26 44 26 62ZM74 62Q62 58 58 42Q72 44 74 62ZM74 62Q86 56 94 42Q76 44 74 62Z"/></g>')),
    ("yashi", 4, "ヤシ{科|か}{樹林|じゅりん}", "やしかじゅりん", "ヤシ、やし、やしの木、ヤシ科樹林", "haimatsu、chikurin",
     "{葉|は}が{両側|りょうがわ}にたれている{木|き}だよ。{暖|あたた}かい{南|みなみ}の{島|しま}に{生|は}える、ヤシの{木|き}の{林|はやし}は、{何|なに}かな？",
     "ヤシの{仲間|なかま}の{木|き}が{生|は}えているところです。{葉|は}がたれているようすに{似|に}た{形|かたち}です。",
     _symbol_svg('<path d="M50 24V88H86M50 30C46 8 18 8 10 36M50 30C54 8 82 8 90 36"/>'),
     _symbol_picture('<path d="M0 92Q50 80 100 92V100H0Z" fill="#ecd9a0"/><path d="M44 92Q42 60 52 30" fill="none" stroke="#a5713c" stroke-width="8"/><g fill="none" stroke="#4f9a43" stroke-width="8"><path d="M52 30Q34 10 10 30M52 30Q70 10 94 30M52 30Q36 24 20 52M52 30Q70 24 84 52M52 30Q50 14 58 4"/></g><circle cx="47" cy="36" r="5" fill="#6b4423"/><circle cx="58" cy="37" r="5" fill="#6b4423"/>')),
    ("haimatsu", 4, "ハイマツ{地|ち}", "はいまつち", "ハイマツ、はいまつ、這松", "yashi、hatake",
     "{矢印|やじるし}が{下|した}を{向|む}いているような{形|かたち}だよ。{高|たか}い{山|やま}で、{地面|じめん}をはうように{生|は}える{松|まつ}のところは、{何|なに}かな？",
     "{高|たか}い{山|やま}で、{地面|じめん}をはうように{低|ひく}く{生|は}える「ハイマツ」が{広|ひろ}がるところです。",
     _symbol_svg('<path d="M50 12V80M12 42L50 82L88 42"/>', 9),
     _symbol_picture('<rect width="100" height="100" rx="8" fill="#dcecf5"/><path d="M0 96L52 12L100 96Z" fill="#a8a196"/><path d="M52 12L66 36L56 32L48 38L40 32Z" fill="#fff"/><g fill="#3f7d4c"><ellipse cx="28" cy="84" rx="24" ry="9"/><ellipse cx="66" cy="80" rx="26" ry="9"/><ellipse cx="48" cy="92" rx="30" ry="8"/></g>')),
)})


# 一覧だけに出す記号（線や面で表すもの・数字がつくもの）。1つの形を見て答えるクイズには向かないので、チャレンジには出さない。
_GRAY, _OCHRE, _BLUE, _WATER = "#808080", "#c0943a", "#2f66b3", "#bccbe8"


def _p(d, color=_GRAY, width=4, extra=""):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" {extra}/>'


def _h(ys, color=_GRAY, width=3, dash="", x0=4, x1=96):
    return "".join(_p(f"M{x0} {y}H{x1}", color, width, f'stroke-dasharray="{dash}"' if dash else "") for y in ys)


def _map_svg(body):
    return f'<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">{body}</svg>'


def _t(text, x, y, size, color="#231815"):
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="middle" font-family="sans-serif" fill="{color}">{text}</text>'


def _jr(y=50, x0=4, x1=96, double=False, w=11):
    out, x, dark = "", x0, True
    while x < x1:
        end = min(x + 23, x1)
        if not dark:
            out += f'<rect x="{x}" y="{y-w/2}" width="{end-x}" height="{w}" fill="#fff" stroke="{_GRAY}" stroke-width="2"/>'
            out += _p(f"M{(x+end)/2} {y-w/2}V{y+w/2}", _GRAY, 3) if double else ""
        else:
            out += f'<rect x="{x}" y="{y-w/2}" width="{end-x}" height="{w}" fill="{_GRAY}"/>'
        x, dark = end, not dark
    return out


def _rail(y=50, ticks=(20, 50, 80), x0=4, x1=96, width=5, tick=9):
    return _p(f"M{x0} {y}H{x1}", _GRAY, width) + "".join(_p(f"M{x} {y-tick}V{y+tick}", _GRAY, 3) for x in ticks)


def _hatch(y, x0=32, x1=68, h=8):
    return (f'<rect x="{x0}" y="{y-h}" width="{x1-x0}" height="{2*h}" fill="#fff"/>'
            + "".join(_p(f"M{x} {y-h}L{x+7} {y+h}", _GRAY, 2.5) for x in range(x0, x1 - 5, 5)))


def _box(y=50, color=_GRAY, dash="", h=16):
    return f'<rect x="34" y="{y-h/2}" width="32" height="{h}" fill="#fff" stroke="{color}" stroke-width="3" ' + (f'stroke-dasharray="{dash}"' if dash else "") + '/>'


def _dots(points, color, r=2.6):
    return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>' for x, y in points)


def _scatter(color, cols=9, rows=7, r=2.8):
    return _dots([(14 + c * 9 + (row % 2) * 4 + (c * row) % 3, 22 + row * 9 + (c * 5 + row) % 4) for row in range(rows) for c in range(cols)], color, r)


def _tunnel(y, body, color=_GRAY, dash="6 5"):
    return body + f'<rect x="30" y="{y-12}" width="40" height="24" fill="#fff"/>' + _p(f"M30 {y-10}Q38 {y} 30 {y+10}M70 {y-10}Q62 {y} 70 {y+10}", _GRAY, 3) + _p(f"M37 {y}H63", color, 4, f'stroke-dasharray="{dash}"')


def _cliff(color):
    return _p("M8 74V38L15 28L22 38V74M22 38L29 28L36 38V74M36 38L43 28L50 38V74M50 38L57 28L64 38V74M64 38L71 28L78 38V74M78 38L85 28L92 38V74" , color, 3) + "".join(_p(f"M{x} {y}L{x+6} {y-3}", color, 2.5) for x in (8, 22, 36, 50, 64, 78) for y in (50, 61, 72))


_RINGS = "M8 44Q12 20 44 22Q84 18 92 46Q84 78 50 80Q14 78 8 44ZM26 46Q30 32 50 34Q74 32 76 48Q70 66 50 67Q30 66 26 46ZM40 50Q42 43 52 44Q62 45 60 52Q54 58 46 57Q39 56 40 50Z"
_LOOP = "M10 62Q12 38 36 36Q56 22 82 24Q96 32 88 54Q80 66 64 66Q56 82 34 78Q10 80 10 62Z"
_BUILD = '<rect x="18" y="26" width="64" height="48" fill="{fill}" stroke="#e8834f" stroke-width="3" {extra}/>'
_CLIP = '<g stroke="#e8834f" stroke-width="3">' + "".join(f'<path d="M{x} 26L{min(x+40,82)} {26+min(40,82-x)*1.2}"/>' for x in range(18, 82, 12)) + '<path d="M18 40L46 74M18 56L33 74"/></g>'
_CLIP2 = '<g stroke="#e8834f" stroke-width="3" transform="translate(100 0) scale(-1 1)">' + "".join(f'<path d="M{x} 26L{min(x+40,82)} {26+min(40,82-x)*1.2}"/>' for x in range(18, 82, 12)) + '<path d="M18 40L46 74M18 56L33 74"/></g>'
_TREAD = "".join(_p(f"M{x} 42V58", _GRAY, 2.5) for x in range(8, 96, 6))

SYMBOL_GROUPS = (("road", "{道路|どうろ}"), ("rail", "{鉄道|てつどう}"), ("river", "{川|かわ}・{湖|みずうみ}・{海|うみ}"), ("building", "{建物|たてもの}"),
                 ("structure", "{人|ひと}がつくったもの"), ("land", "{山|やま}や{土地|とち}の{形|かたち}"), ("depth", "{水|みず}の{底|そこ}の{形|かたち}"),
                 ("border", "{境|さかい}の{線|せん}"), ("number", "{高|たか}さ・{深|ふか}さの{数字|すうじ}"))

# key, なかま, 名前, よみ, 意味, 記号
SYMBOL_EXTRAS = {row[0]: dict(zip(("group", "name", "reading", "origin", "svg"), row[1:])) for row in (
    ("road_walk2", "road", "2{車線|しゃせん}の{道路|どうろ}（{歩道|ほどう}あり）", "にしゃせんのどうろ。ほどうあり", "はばが13メートルから19.5メートルの{道路|どうろ}です。", _map_svg(_h((38, 62)))),
    ("road_2", "road", "2{車線|しゃせん}の{道路|どうろ}（{歩道|ほどう}なし）", "にしゃせんのどうろ。ほどうなし", "はばが5.5メートルから13メートルの{道路|どうろ}です。", _map_svg(_h((41, 59)))),
    ("road_1", "road", "1{車線|しゃせん}の{道路|どうろ}", "いっしゃせんのどうろ", "はばが3メートルから5.5メートルの{道路|どうろ}です。", _map_svg(_h((44, 56)))),
    ("road_light", "road", "{軽車道|けいしゃどう}", "けいしゃどう", "はばが1メートルから3メートルの、せまい{道|みち}です。", _map_svg(_h((50,), width=6))),
    ("road_foot", "road", "{徒歩道|とほどう}", "とほどう", "はばが1メートルより{細|ほそ}い、{歩|ある}くための{道|みち}です。", _map_svg(_h((50,), width=6, dash="17 8"))),
    ("road_toll", "road", "{有料|ゆうりょう}{道路|どうろ}", "ゆうりょうどうろ", "{通|とお}るときにお{金|かね}がかかる{道路|どうろ}です。", _map_svg(_h((36, 64), width=6) + _dots([(18, 50), (39, 50), (61, 50), (82, 50)], _GRAY, 5))),
    ("road_divider", "road", "{分離帯|ぶんりたい}", "ぶんりたい", "{道路|どうろ}のまん{中|なか}で、{行|い}く{車|くるま}と{来|く}る{車|くるま}を{分|わ}けるところです。", _map_svg(_h((36, 64), width=5) + _p("M8 50H56M66 50H96", _GRAY, 3))),
    ("road_snow", "road", "{雪|ゆき}おおい{等|など}（{道路|どうろ}）", "どうろの、ゆきおおい", "{雪|ゆき}や{石|いし}が{落|お}ちてこないように、{道路|どうろ}にかけた{屋根|やね}です。", _map_svg(_h((42, 58)) + _hatch(50))),
    ("road_garden", "road", "{庭園路|ていえんろ}", "ていえんろ", "{公園|こうえん}の{中|なか}などにある、ふつうの{車|くるま}が{通|とお}れない{道|みち}です。", _map_svg(_h((42, 58), dash="11 6"))),
    ("road_steps", "road", "{石段|いしだん}", "いしだん", "{石|いし}などでできた{階段|かいだん}です。", _map_svg(_h((42, 58)) + _TREAD)),
    ("road_number", "road", "{国道|こくどう}{番号|ばんごう}", "こくどうばんごう", "{国道|こくどう}の{番号|ばんごう}です。{青|あお}いおにぎりのような{形|かたち}です。", _map_svg('<path d="M50 90C24 76 8 46 10 24C24 10 76 10 90 24C92 46 76 76 50 90Z" fill="#2f66b3"/>' + _t("408", 50, 55, 32, "#fff").replace("<text", '<text font-weight="700"'))),
    ("road_express", "road", "{高速|こうそく}{道路|どうろ}", "こうそくどうろ", "{車|くるま}が{速|はや}く{走|はし}るための{道路|どうろ}です。{緑色|みどりいろ}でぬります。", _map_svg('<rect x="4" y="34" width="92" height="32" fill="#9bd09f"/>' + _h((34, 66), width=5))),
    ("road_national", "road", "{国道|こくどう}", "こくどう", "{国|くに}が{決|き}めた、{大切|たいせつ}な{道路|どうろ}です。{赤|あか}っぽい{色|いろ}でぬります。", _map_svg('<rect x="4" y="34" width="92" height="32" fill="#e28d8d"/>' + _h((34, 66), width=5))),
    ("road_pref", "road", "{都道府県道|とどうふけんどう}", "とどうふけんどう", "{都道府県|とどうふけん}が{決|き}めた{道路|どうろ}です。{黄色|きいろ}でぬります。", _map_svg('<rect x="4" y="34" width="92" height="32" fill="#f2ee70"/>' + _h((34, 66), width=5))),
    ("road_bridge", "road", "{道路橋|どうろきょう}", "どうろきょう", "{川|かわ}や{谷|たに}などをわたる、{道路|どうろ}の{橋|はし}です。", _map_svg(_p("M4 42H26M74 42H96M4 58H26M74 58H96", _GRAY, 3) + _p("M24 32L32 42H68L76 32M24 68L32 58H68L76 68", _GRAY, 4))),
    ("road_tunnel", "road", "トンネル（{道路|どうろ}）", "どうろの、とんねる", "{道路|どうろ}が、{山|やま}などの{中|なか}を{通|とお}るところです。{中|なか}は{点線|てんせん}でかきます。", _map_svg(_p("M4 42H28M72 42H96M4 58H28M72 58H96", _GRAY, 4) + _p("M28 34Q40 50 28 66M72 34Q60 50 72 66", _GRAY, 4) + _p("M40 42H62M40 58H62", _GRAY, 3, 'stroke-dasharray="6 4"'))),
    ("road_wide", "road", "{真幅|しんぷく}{道路|どうろ}", "しんぷくどうろ", "はばが19.5メートル{以上|いじょう}の{広|ひろ}い{道路|どうろ}です。{本当|ほんとう}のはばに{合|あ}わせてかきます。", _map_svg(_h((28, 72), width=6))),
    ("jr_double", "rail", "JR{線|せん}（{複線|ふくせん}）", "じぇいあーるせん、ふくせん", "{線路|せんろ}が2{本|ほん}{以上|いじょう}ならぶ、JRの{鉄道|てつどう}です。{白|しろ}いところに{線|せん}が{入|はい}ります。", _map_svg(_jr(double=True))),
    ("jr_single", "rail", "JR{線|せん}（{単線|たんせん}）", "じぇいあーるせん、たんせん", "{線路|せんろ}が1{本|ほん}の、JRの{鉄道|てつどう}です。", _map_svg(_jr())),
    ("rail_double", "rail", "JR{以外|いがい}の{鉄道|てつどう}（{複線|ふくせん}）", "じぇいあーるいがいのてつどう、ふくせん", "{線路|せんろ}が2{本|ほん}{以上|いじょう}ならぶ、JRではない{鉄道|てつどう}です。{短|みじか}い{線|せん}が2{本|ほん}ずつあります。", _map_svg(_rail(ticks=(14, 21, 46, 53, 79, 86)))),
    ("rail_single", "rail", "JR{以外|いがい}の{鉄道|てつどう}（{単線|たんせん}）", "じぇいあーるいがいのてつどう、たんせん", "{線路|せんろ}が1{本|ほん}の、JRではない{鉄道|てつどう}です。", _map_svg(_rail())),
    ("subway", "rail", "{地下鉄|ちかてつ}", "ちかてつ", "{地面|じめん}の{下|した}を{走|はし}る{鉄道|てつどう}です。{黄土色|おうどいろ}の{点線|てんせん}です。", _map_svg(_p("M4 50H66", _OCHRE, 6, 'stroke-dasharray="11 7"') + _p("M80 38Q68 50 80 62", _GRAY, 4) + _rail(ticks=(88,), x0=80))),
    ("tram", "rail", "{路面|ろめん}の{鉄道|てつどう}", "ろめんのてつどう", "{道路|どうろ}の{上|うえ}を{走|はし}る{電車|でんしゃ}の{線路|せんろ}です。", _map_svg(_h((36, 64)) + _h((50,), width=5))),
    ("special_rail", "rail", "{特殊|とくしゅ}{鉄道|てつどう}", "とくしゅてつどう", "{物|もの}を{運|はこ}ぶためなどに、{特別|とくべつ}につくった{鉄道|てつどう}です。{工場|こうじょう}の{中|なか}の{線路|せんろ}などです。", _map_svg(_rail(ticks=(12, 31, 50, 69, 88), width=3))),
    ("lift", "rail", "リフト・ロープウェイ（{索道|さくどう}）", "りふと、ろーぷうぇい", "ロープにつるした{乗|の}り{物|もの}が{通|とお}るところです。", _map_svg(_h((50,), width=2.5) + '<g fill="#808080"><path d="M12 54L22 42V50L30 46L22 58V52Z"/><path d="M40 54L50 42V50L58 46L50 58V52Z"/><path d="M68 54L78 42V50L86 46L78 58V52Z"/></g>')),
    ("station_jr", "rail", "{駅|えき}（JR{線|せん}）", "じぇいあーるせんの、えき", "JRの{駅|えき}です。{線路|せんろ}のとちゅうに{白|しろ}い{四角|しかく}をかきます。", _map_svg(_jr() + _box())),
    ("station_other", "rail", "{駅|えき}（JR{以外|いがい}）", "じぇいあーるいがいの、えき", "JRではない{鉄道|てつどう}の{駅|えき}です。", _map_svg(_rail(ticks=(16, 84)) + _box())),
    ("siding", "rail", "{側線|そくせん}", "そくせん", "{駅|えき}や{車庫|しゃこ}などで、{本線|ほんせん}から{分|わ}かれた{線路|せんろ}です。", _map_svg(_jr(y=30) + _p("M28 36L40 74H96M34 54H96", _GRAY, 3))),
    ("jr_building", "rail", "{建設中|けんせつちゅう}・{休止中|きゅうしちゅう}の{鉄道|てつどう}（JR）", "けんせつちゅう、きゅうしちゅうの、じぇいあーるせん", "つくっているとちゅうか、{今|いま}は{電車|でんしゃ}が{走|はし}っていないJRの{線路|せんろ}です。", _map_svg(_h((43, 57)) + "".join(_p(f"M{x} 43V57", _GRAY, 3) for x in (16, 39, 62, 85)))),
    ("rail_building", "rail", "{建設中|けんせつちゅう}・{休止中|きゅうしちゅう}の{鉄道|てつどう}（JR{以外|いがい}）", "けんせつちゅう、きゅうしちゅうの、じぇいあーるいがいのてつどう", "つくっているとちゅうか、{今|いま}は{電車|でんしゃ}が{走|はし}っていない、JRではない{線路|せんろ}です。", _map_svg(_p("M4 50H28M36 50H64M72 50H96", _GRAY, 6) + "".join(_p(f"M{x} 41V59", _GRAY, 3) for x in (16, 50, 84)))),
    ("rail_bridge", "rail", "{鉄道橋|てつどうきょう}・{高架|こうか}", "てつどうきょう、こうか", "{川|かわ}や{道路|どうろ}の{上|うえ}を{通|とお}る、{線路|せんろ}の{橋|はし}です。", _map_svg(_jr() + _p("M20 36H80M20 64H80", _GRAY, 3) + _dots([(32, 32), (68, 32), (32, 68), (68, 68)], _GRAY, 4))),
    ("rail_tunnel", "rail", "トンネル（{鉄道|てつどう}）", "てつどうの、とんねる", "{線路|せんろ}が、{山|やま}などの{中|なか}を{通|とお}るところです。{中|なか}は{黄土色|おうどいろ}の{点線|てんせん}です。", _map_svg(_tunnel(50, _jr(), _OCHRE, "9 6"))),
    ("rail_snow", "rail", "{雪|ゆき}おおい{等|など}（{鉄道|てつどう}）", "てつどうの、ゆきおおい", "{雪|ゆき}や{石|いし}が{落|お}ちてこないように、{線路|せんろ}にかけた{屋根|やね}です。", _map_svg(_jr() + _hatch(50))),
    ("station_special", "rail", "{駅|えき}（{路面|ろめん}の{鉄道|てつどう}・リフトなど）", "ろめんのてつどうや、りふとなどの、えき", "{路面|ろめん}の{鉄道|てつどう}、リフト、{特殊|とくしゅ}{鉄道|てつどう}の{駅|えき}です。", _map_svg(_h((40, 60)) + _h((50,), width=4) + _box(h=13))),
    ("station_subway", "rail", "{駅|えき}（{地下鉄|ちかてつ}）", "ちかてつの、えき", "{地下鉄|ちかてつ}の{駅|えき}です。{黄土色|おうどいろ}の{点線|てんせん}の{四角|しかく}です。", _map_svg(_p("M4 50H34M66 50H96", _OCHRE, 6, 'stroke-dasharray="11 6"') + _box(color=_OCHRE, dash="8 4"))),
    ("river_1", "river", "1{条|じょう}{河川|かせん}", "いちじょうかせん", "{細|ほそ}い{川|かわ}です。1{本|ほん}の{青|あお}い{線|せん}でかきます。", _map_svg('<path d="M66 50Q72 24 96 20V84H68Q60 66 66 50Z" fill="#bccbe8"/>' + _p("M4 26Q20 24 24 38Q38 46 66 50Q60 66 68 84M66 50Q72 24 96 20", _BLUE, 4))),
    ("river_2", "river", "2{条|じょう}{河川|かせん}・{湖沼|こしょう}", "にじょうかせん、こしょう", "{広|ひろ}い{川|かわ}や、{湖|みずうみ}、{沼|ぬま}です。{岸|きし}を{線|せん}でかき、{中|なか}を{水色|みずいろ}にぬります。", _map_svg('<path d="M4 18Q22 16 24 36Q40 42 48 62V78Q26 66 12 40Q2 30 4 18Z" fill="#bccbe8"/><path d="M66 16H78V36Q94 40 92 52H98V62H92Q86 80 70 76Q50 70 56 50Q58 40 66 38Z" fill="#bccbe8"/>' + _p("M4 18Q22 16 24 36Q40 42 48 62M4 18Q2 30 12 40Q26 66 48 78M66 16V38Q58 40 56 50Q50 70 70 76Q86 80 92 62H98M78 16V36Q94 40 92 52H98", _BLUE, 3))),
    ("water_under", "river", "{地下|ちか}の{水路|すいろ}", "ちかのすいろ", "{地面|じめん}の{下|した}を{通|とお}る{水|みず}の{道|みち}です。{地下|ちか}は{点線|てんせん}でかきます。", _map_svg(_p("M4 50H26M74 50H96", _BLUE, 4) + _p("M28 40Q36 50 28 60M72 40Q64 50 72 60", _GRAY, 3) + _p("M37 50H63", _BLUE, 4, 'stroke-dasharray="7 4"'))),
    ("water_bridge", "river", "{空間|くうかん}の{水路|すいろ}", "くうかんのすいろ", "{橋|はし}の{上|うえ}などを{通|とお}る{水|みず}の{道|みち}です。", _map_svg(_h((50,), _BLUE, 4) + '<rect x="24" y="44" width="52" height="12" fill="#fff" stroke="#808080" stroke-width="3"/>')),
    ("river_dry", "river", "かれ{川|かわ}", "かれがわ", "いつもは{水|みず}が{流|なが}れていない{川|かわ}です。{点々|てんてん}でかきます。", _map_svg('<rect x="4" y="38" width="92" height="24" fill="#bccbe8"/>' + _h((38, 62), _BLUE, 3) + '<rect x="28" y="30" width="44" height="40" fill="#fff"/>' + _dots([(31 + c * 6 + (r % 2) * 3, 33 + r * 7) for r in range(6) for c in range(7)], "#c8743c", 1.8))),
    ("coast", "river", "{海岸線|かいがんせん}", "かいがんせん", "{海|うみ}と{陸|りく}の{境目|さかいめ}の{線|せん}です。", _map_svg('<path d="M6 42L36 18Q44 34 56 32Q74 24 96 28V84H10Q22 60 6 42Z" fill="#bccbe8"/>' + _p("M10 84Q22 60 6 42M36 18Q44 34 56 32Q74 24 96 28", _BLUE, 4))),
    ("flow", "river", "{流水|りゅうすい}{方向|ほうこう}", "りゅうすいほうこう", "{川|かわ}の{水|みず}が{流|なが}れる{向|む}きです。{矢印|やじるし}でかきます。", _map_svg('<path d="M56 10H82Q90 36 62 90H22Q58 50 56 10Z" fill="#bccbe8"/>' + _p("M56 10Q58 50 22 90M82 10Q90 36 62 90", _BLUE, 3) + _p("M70 28Q68 50 54 70", _GRAY, 5) + '<path d="M44 82L48 60L64 70Z" fill="#808080"/>')),
    ("ferry", "river", "{水上|すいじょう}・{海上|かいじょう}{交通|こうつう}", "すいじょう、かいじょうこうつう", "{船|ふね}が{通|とお}る{道|みち}です。{船|ふね}の{形|かたち}と{点線|てんせん}でかきます。", _map_svg('<rect x="4" y="14" width="92" height="72" fill="#bccbe8"/>' + _p("M30 50H94", _GRAY, 4, 'stroke-dasharray="10 7"') + '<path d="M8 43H22L30 50L22 57H8Z" fill="#fff" stroke="#808080" stroke-width="3"/>')),
    ("normal_building", "building", "{普通|ふつう}{建物|たてもの}", "ふつうたてもの", "{家|いえ}など、ふつうの{建物|たてもの}です。", _map_svg(_BUILD.format(fill="#fbdcb9", extra=""))),
    ("solid_building", "building", "{堅|けん}ろう{建物|たてもの}", "けんろうたてもの", "3{階|かい}{以上|いじょう}で60メートルより{低|ひく}い、{木造|もくぞう}ではないじょうぶな{建物|たてもの}です。", _map_svg(_BUILD.format(fill="#fff", extra="") + _CLIP)),
    ("tall_building", "building", "{高層|こうそう}{建物|たてもの}", "こうそうたてもの", "{高|たか}さが60メートル{以上|いじょう}の{高|たか}い{建物|たてもの}です。", _map_svg(_BUILD.format(fill="#fff", extra="") + _CLIP + _CLIP2)),
    ("open_building", "building", "{無壁舎|むへきしゃ}", "むへきしゃ", "{横|よこ}のかべがない{建物|たてもの}です。{温室|おんしつ}や{市場|いちば}などです。", _map_svg(_BUILD.format(fill="#fff", extra='stroke-dasharray="9 5"') + _CLIP)),
    ("point", "building", "{指示点|しじてん}", "しじてん", "{決|き}まった{記号|きごう}がないものの{場所|ばしょ}を{示|しめ}す{点|てん}です。{横|よこ}に{名前|なまえ}を{書|か}きます。", _map_svg(_dots([(50, 50)], "#231815", 8))),
    ("tank", "structure", "タンク", "たんく", "ガスや{石油|せきゆ}などをためておく、{大|おお}きな{入|い}れ{物|もの}です。", _map_svg('<circle cx="50" cy="50" r="34" fill="#fff" stroke="#e8834f" stroke-width="3" stroke-dasharray="12 5"/><g stroke="#e8834f" stroke-width="3"><path d="M30 24L76 70M20 34L66 80M44 18L82 56M17 52L48 83"/></g>')),
    ("mine_mouth", "structure", "{坑口|こうぐち}", "こうぐち", "{地面|じめん}の{下|した}へ{入|はい}る、{穴|あな}の{入|い}り{口|ぐち}です。", _map_svg(_p("M20 64Q50 22 80 64", _GRAY, 7))),
    ("gate", "structure", "{水門|すいもん}", "すいもん", "{開|あ}けたり{閉|し}めたりして、{水|みず}の{流|なが}れや{量|りょう}を{調整|ちょうせい}する{門|もん}です。", _map_svg(_h((50,), x0=14, x1=86) + _dots([(14, 50), (86, 50)], _GRAY, 9))),
    ("breakwater", "structure", "{防波堤|ぼうはてい}{等|など}", "ぼうはていなど", "{港|みなと}を{大|おお}きな{波|なみ}から{守|まも}るかべです。", _map_svg('<rect x="4" y="12" width="92" height="76" fill="#bccbe8"/><path d="M4 12H34L20 34L4 62Z" fill="#fff"/>' + _p("M34 12L20 34L4 62", _BLUE, 3) + _p("M20 34L56 70L86 34", _GRAY, 14) + _p("M20 34L56 70L86 34", "#fff", 9))),
    ("dam", "structure", "ダム", "だむ", "{川|かわ}の{水|みず}をせき{止|と}めて、ためておくところです。", _map_svg('<path d="M4 50Q24 50 40 24H66V76H40Q24 50 4 50Z" fill="#bccbe8"/>' + _p("M4 50Q24 50 40 24H66M4 50Q24 50 40 76H66", _BLUE, 3) + '<rect x="68" y="20" width="16" height="60" fill="#d8d8d8" stroke="#808080" stroke-width="3"/>' + _dots([(66, y) for y in range(26, 80, 9)], _GRAY, 3))),
    ("weir", "structure", "せき", "せき", "{川|かわ}の{水|みず}を{取|と}り{入|い}れるためなどに、{水|みず}をせき{止|と}めるものです。", _map_svg(_h((58,), width=5) + _h((42,), width=5, dash="14 6"))),
    ("groyne", "structure", "{水制|すいせい}", "すいせい", "{水|みず}の{勢|いきお}いを{弱|よわ}めて、{岸|きし}がけずられるのを{防|ふせ}ぐものです。", _map_svg(_dots([(18 + c * 13, 34 + r * 15) for r in range(3) for c in range(6)], _GRAY, 4.5))),
    ("powerline", "structure", "{送電線|そうでんせん}", "そうでんせん", "{発電所|はつでんしょ}でつくった{電気|でんき}を{送|おく}る{線|せん}です。", _map_svg(_h((50,), width=4) + _dots([(x, y) for x in (16, 50, 84) for y in (38, 62)], _GRAY, 4))),
    ("area_border", "border", "{特定|とくてい}{地区界|ちくかい}", "とくていちくかい", "{公園|こうえん}、{牧場|ぼくじょう}、{飛行場|ひこうじょう}などの{広|ひろ}さを{表|あらわ}す{線|せん}です。", _map_svg(_h((50,), "#999", 4, "15 7"))),
    ("contour", "land", "{主|しゅ}{曲線|きょくせん}（{等高線|とうこうせん}）", "しゅきょくせん。とうこうせん", "{高|たか}さが{同|おな}じところを{結|むす}んだ{線|せん}です。10メートルごとにかきます。", _map_svg(_p(_RINGS, _OCHRE, 3))),
    ("contour_bold", "land", "{計|けい}{曲線|きょくせん}（{等高線|とうこうせん}）", "けいきょくせん。とうこうせん", "50メートルごとにかく、{太|ふと}い{等高線|とうこうせん}です。", _map_svg(_p(_LOOP, _OCHRE, 7))),
    ("contour_dash", "land", "{補助|ほじょ}{曲線|きょくせん}（{等高線|とうこうせん}）", "ほじょきょくせん。とうこうせん", "ふつうの{等高線|とうこうせん}だけでは{形|かたち}が{分|わ}かりにくいところにかく、{点線|てんせん}です。", _map_svg(_p("M10 50Q14 28 50 28Q88 28 90 50Q86 72 50 72Q14 72 10 50Z", _OCHRE, 3, 'stroke-dasharray="11 6"'))),
    ("hollow_big", "land", "おう{地|ち}（{大|だい}）", "おうち、だい", "まわりより{低|ひく}い、{大|おお}きなくぼ{地|ち}です。{内側|うちがわ}に{短|みじか}い{線|せん}をかきます。", _map_svg(_p("M8 50Q12 20 50 20Q88 20 92 50Q88 80 50 80Q12 80 8 50Z", _OCHRE, 3) + _p("M50 20V30M50 80V70M8 50H18M92 50H82M21 30L28 37M79 30L72 37M21 70L28 63M79 70L72 63", _OCHRE, 3))),
    ("hollow_small", "land", "おう{地|ち}（{小|しょう}）", "おうち、しょう", "まわりより{低|ひく}い、{小|ちい}さなくぼ{地|ち}です。{矢印|やじるし}で{示|しめ}します。", _map_svg(_p("M18 48Q22 30 50 30Q78 32 78 50Q74 66 48 66Q18 66 18 48Z", _OCHRE, 3) + _p("M92 12L56 46", _OCHRE, 5) + '<path d="M46 56L52 38L66 50Z" fill="#c0943a"/>')),
    ("gully", "land", "{雨裂|うれつ}", "うれつ", "{雨|あめ}の{水|みず}で{地面|じめん}がけずられてできた、みぞです。", _map_svg(_p("M6 34Q30 10 48 34T94 34M6 54Q30 30 48 54T94 54M6 74Q30 50 48 74T94 74", _OCHRE, 3) + _p("M54 22L44 84", _OCHRE, 6))),
    ("rock_cliff", "land", "{岩|いわ}がけ", "いわがけ", "{岩|いわ}でできたがけです。", _map_svg(_cliff(_OCHRE))),
    ("rock_big", "land", "{岩|いわ}（{大|だい}）", "いわ、だい", "{大|おお}きな{岩|いわ}です。", _map_svg(f'<g fill="none" stroke="{_OCHRE}" stroke-width="3">{_ROCK}<path d="M34 46q6 6 12 0M54 42q6 6 12 0M42 60q6 6 12 0"/></g>')),
    ("rock_small", "land", "{岩|いわ}（{小|しょう}）", "いわ、しょう", "{小|ちい}さな{岩|いわ}です。", _map_svg(_p("M18 26Q28 18 42 28L38 40H22ZM60 32Q72 22 84 32Q80 46 66 42ZM24 66Q34 56 46 66Q40 76 26 74ZM60 64Q72 56 82 66Q76 78 62 74Z", _OCHRE, 4))),
    ("gravel", "land", "{砂|すな}れき{地|ち}", "されきち", "{砂|すな}や{小石|こいし}が{広|ひろ}がっているところです。", _map_svg(_scatter(_OCHRE))),
    ("wetland", "land", "{湿地|しっち}", "しっち", "{水|みず}を{多|おお}くふくんだ、じめじめした{土地|とち}です。", _map_svg(_p("M20 20H54M62 20H80M8 30H38M46 30H86M16 40H60M68 40H94M6 50H40M50 50H90M18 60H66M74 60H92M8 70H46M54 70H84M24 80H72", _BLUE, 3))),
    ("snow", "land", "{万年雪|まんねんゆき}", "まんねんゆき", "{夏|なつ}になってもとけずに{残|のこ}る{雪|ゆき}です。", _map_svg(_scatter(_BLUE))),
    ("waterfall", "land", "{滝|たき}", "たき", "{川|かわ}の{水|みず}が、{高|たか}いところから{落|お}ちるところです。", _map_svg('<path d="M54 6L94 28L46 94L6 72Z" fill="#bccbe8"/>' + _p("M54 6L6 72M94 28L46 94", _BLUE, 3) + _p("M40 26L80 48", _GRAY, 7) + _dots([(36, 40), (47, 46), (58, 52), (69, 58), (32, 50), (43, 56), (54, 62)], _GRAY, 4))),
    ("earth_cliff", "land", "{土|つち}がけ", "つちがけ", "{土|つち}でできたがけです。{地面|じめん}をけずったところと、{土|つち}をもったところがあります。", _map_svg(_h((40,), _OCHRE, 4) + "".join(_p(f"M{x} 40V58", _OCHRE, 3) for x in range(6, 98, 11)))),
    ("depth_line", "depth", "{等深線|とうしんせん}（{主|しゅ}{曲線|きょくせん}）", "とうしんせん。しゅきょくせん", "{水|みず}の{深|ふか}さが{同|おな}じところを{結|むす}んだ{線|せん}です。", _map_svg(_p(_RINGS, _BLUE, 3))),
    ("depth_bold", "depth", "{等深線|とうしんせん}（{計|けい}{曲線|きょくせん}）", "とうしんせん。けいきょくせん", "{水|みず}の{深|ふか}さを{読|よ}みやすくするための、{太|ふと}い{線|せん}です。", _map_svg(_p(_LOOP, _BLUE, 7))),
    ("depth_dash", "depth", "{等深線|とうしんせん}（{補助|ほじょ}{曲線|きょくせん}）", "とうしんせん。ほじょきょくせん", "ふつうの{線|せん}だけでは{形|かたち}が{分|わ}かりにくいところにかく、{点線|てんせん}です。", _map_svg(_p("M10 50Q14 28 50 28Q88 28 90 50Q86 72 50 72Q14 72 10 50Z", _BLUE, 3, 'stroke-dasharray="11 6"'))),
    ("depth_hollow", "depth", "おう{地|ち}（{水|みず}の{底|そこ}）", "みずのそこの、おうち", "{水|みず}の{底|そこ}にある、まわりより{深|ふか}いくぼ{地|ち}です。", _map_svg(_p("M18 48Q22 30 50 30Q78 32 78 50Q74 66 48 66Q18 66 18 48Z", _BLUE, 3) + _p("M92 12L56 46", _BLUE, 5) + '<path d="M46 56L52 38L66 50Z" fill="#2f66b3"/>')),
    ("depth_cliff_big", "depth", "{湖底|こてい}{急斜面|きゅうしゃめん}（{大|だい}）", "こていきゅうしゃめん、だい", "{湖|みずうみ}の{底|そこ}にある、{大|おお}きくて{急|きゅう}な{坂|さか}です。", _map_svg(_cliff(_BLUE))),
    ("depth_cliff_small", "depth", "{湖底|こてい}{急斜面|きゅうしゃめん}（{小|しょう}）", "こていきゅうしゃめん、しょう", "{湖|みずうみ}の{底|そこ}にある、{小|ちい}さくて{急|きゅう}な{坂|さか}です。", _map_svg(_h((40,), _BLUE, 4) + "".join(_p(f"M{x} 40V58", _BLUE, 3) for x in range(6, 98, 11)))),
    ("tideland", "depth", "{干潟|ひがた}", "ひがた", "{潮|しお}が{引|ひ}くと{出|で}てきて、{満|み}ちると{海|うみ}にかくれる、{砂|すな}やどろの{土地|とち}です。", _map_svg('<path d="M4 46Q42 46 44 12H56Q58 46 96 46V88H4Z" fill="#bccbe8"/>' + _p("M4 46Q42 46 44 12M56 12Q58 46 96 46", _BLUE, 3) + _p("M4 62Q34 62 44 48M56 48Q66 62 96 62", _BLUE, 3, 'stroke-dasharray="8 5"') + _dots([(10, 54), (18, 53), (26, 54), (34, 52), (66, 52), (74, 54), (82, 53), (90, 54)], "#c8743c", 2))),
    ("tide_rock", "depth", "{隠顕岩|いんけんがん}", "いんけんがん", "{潮|しお}が{引|ひ}くと{見|み}えて、{満|み}ちると{水|みず}にかくれる{岩|いわ}です。", _map_svg(f'<rect x="2" y="12" width="96" height="76" fill="#bccbe8"/><g fill="none" stroke="{_OCHRE}" stroke-width="4" stroke-dasharray="12 4">{_ROCK}</g>')),
    ("border_pref", "border", "{都府県界|とふけんかい}", "とふけんかい", "{都府県|とふけん}と{都府県|とふけん}の{境|さかい}の{線|せん}です。", _map_svg(_dots([(10, 50), (90, 50)], _GRAY, 6) + _p("M32 50H68", _GRAY, 8) + _p("M22 38L32 50L22 62M78 38L68 50L78 62", _GRAY, 4))),
    ("border_hokkaido", "border", "{北海道|ほっかいどう}の{振興局界|しんこうきょくかい}", "ほっかいどうの、しんこうきょくかい", "{北海道|ほっかいどう}を{分|わ}けた、{振興局|しんこうきょく}と{振興局|しんこうきょく}の{境|さかい}の{線|せん}です。", _map_svg(_p("M4 50H34M78 50H96", _GRAY, 8) + _dots([(45, 50), (56, 50), (67, 50)], _GRAY, 5))),
    ("border_city", "border", "{市区|しく}{町村界|ちょうそんかい}", "しくちょうそんかい", "{市|し}や{区|く}、{町|まち}、{村|むら}の{境|さかい}の{線|せん}です。", _map_svg(_p("M4 50H36M70 50H96", _GRAY, 5) + _dots([(47, 50), (59, 50)], _GRAY, 5))),
    ("border_island", "border", "{所属界|しょぞくかい}", "しょぞくかい", "{海|うみ}や{湖|みずうみ}にある{島|しま}が、どこのものかを{示|しめ}す{線|せん}です。", _map_svg(_p("M4 50H28M72 50H96", _GRAY, 6) + _dots([(40, 50)], _GRAY, 5))),
    ("height_point", "number", "{標高点|ひょうこうてん}", "ひょうこうてん", "{点|てん}があるところの{高|たか}さを、メートルで{書|か}いたものです。", _map_svg(_dots([(12, 38), (24, 68)], "#231815", 4) + _t("124.7", 56, 47, 27) + _t("125", 56, 77, 27))),
    ("water_height", "number", "{水面|すいめん}{標高|ひょうこう}", "すいめんひょうこう", "{湖|みずうみ}などの{水面|すいめん}の{高|たか}さを{書|か}いたものです。", _map_svg(_p("M4 50H18M82 50H96", "#231815", 4) + _t("125", 50, 61, 32))),
    ("water_depth", "number", "{水深|すいしん}", "すいしん", "{点|てん}があるところの{水|みず}の{深|ふか}さを{書|か}いたものです。", _map_svg(_dots([(20, 56)], "#1230e0", 5) + _t("27", 60, 65, 42, "#1230e0"))),
)}


# ── 地図記号名人の級（2027-01-01） ──
# 初級：社会コアプラス（地理編 p.13〜15）に出てくる33個。中級・上級：ほかの記号から、教科書やテストでよく見るものを選んだ。
# 出題は、中級＝初級＋中級、上級＝全部。
_GEAR = "".join(f'<path d="M50 30V12" transform="rotate({turn} 50 50)"/>' for turn in range(0, 360, 45))
SYMBOLS.update({row[0]: dict(zip(("step", "name", "reading", "forms", "near", "hint", "origin", "svg", "picture"), row[1:])) for row in (
    ("factory", 1, "{工場|こうじょう}", "こうじょう", "工場、こうば、工業", "hatsuden、onsen",
     "{機械|きかい}の{歯車|はぐるま}の{形|かたち}だよ。ものをつくるところは、どこかな？",
     "{機械|きかい}の{歯車|はぐるま}の{形|かたち}からできた{記号|きごう}です。2013{年|ねん}からの{国|くに}の{地形図|ちけいず}（2{万|まん}5{千分|せんぶん}の1）では{使|つか}われていませんが、テストにはよく{出|で}ます。",
     _symbol_svg('<circle cx="50" cy="50" r="21"/>' + _GEAR, 7),
     _symbol_picture('<path d="M8 92V46L30 58V46L52 58V46L74 58V20H90V92Z" fill="#b9c3cc" stroke="#6d7b88" stroke-width="3"/><path d="M78 20V8H86V20" fill="#6d7b88"/><rect x="18" y="70" width="12" height="12" fill="#fff"/><rect x="40" y="70" width="12" height="12" fill="#fff"/><rect x="62" y="70" width="12" height="12" fill="#fff"/>')),
    ("kuwa", 1, "{桑畑|くわばたけ}", "くわばたけ", "桑畑、くわばたけ、桑、くわ、くわばた", "kaju、cha",
     "{桑|くわ}の{木|き}を{横|よこ}から{見|み}た{形|かたち}だよ。カイコのえさになる{葉|は}を{育|そだ}てる{畑|はたけ}は、{何|なに}かな？",
     "{桑|くわ}の{木|き}を{横|よこ}から{見|み}た{形|かたち}の{記号|きごう}です。{桑|くわ}の{葉|は}はカイコのえさで、カイコのまゆから{絹|きぬ}の{糸|いと}をつくります。2013{年|ねん}からの{国|くに}の{地形図|ちけいず}では{使|つか}われていませんが、テストにはよく{出|で}ます。",
     _symbol_svg('<path d="M50 92V42M50 42L24 12M50 42L76 24M50 92H74"/>', 8),
     _symbol_picture('<path d="M50 94V50" stroke="#8a5a2b" stroke-width="8"/><g fill="#5f9c4a" stroke="#3f6f31" stroke-width="3"><path d="M50 50C20 54 10 30 24 14C40 18 50 32 50 50Z"/><path d="M50 50C76 54 92 34 80 18C62 20 50 34 50 50Z"/></g><path d="M30 80Q40 72 50 80Q60 88 70 80" fill="none" stroke="#f2f2e8" stroke-width="7"/>')),
    ("airport", 1, "{空港|くうこう}", "くうこう", "空港、くうこう、飛行場、ひこうじょう", "factory、gyokou",
     "{飛行機|ひこうき}の{形|かたち}だよ。{飛行機|ひこうき}が{飛|と}び{立|た}つところは、どこかな？",
     "{飛行機|ひこうき}の{形|かたち}の{記号|きごう}です。{飛行機|ひこうき}が{発着|はっちゃく}するところです。",
     '<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M46 8h8v30l38 10v10L54 52v26l14 8v6H32v-6l14-8V52L8 58V48l38-10Z" fill="#231815"/></svg>',
     _symbol_picture('<path d="M0 84H100" stroke="#8a96a3" stroke-width="10"/><path d="M14 54L44 46L70 30Q84 24 88 30Q86 38 74 42L58 50L64 64L56 66L46 54L24 60Z" fill="#e8eef4" stroke="#4d6a86" stroke-width="3"/>')),
)})
# 線でかく記号のうち、チャレンジにも出すもの。キーは一覧のキーのまま。名前・言い方・似ている記号・ヒント。
for _key, _level, _name, _forms, _near, _hint in (
    ("jr_single", 1, "JR{線|せん}", "JR線、JR、ジェイアール、じぇいあーる、じぇいあーるせん", "rail_single、subway",
     "{白|しろ}と{黒|くろ}が{交互|こうご}にならぶ{線|せん}だよ。{全国|ぜんこく}を{走|はし}る、JRの{会社|かいしゃ}の{鉄道|てつどう}は？"),
    ("rail_single", 1, "{私鉄|してつ}（JR{以外|いがい}の{鉄道|てつどう}）", "私鉄、してつ、JR以外、JRいがい、JR以外の鉄道", "jr_single、subway",
     "{線|せん}に{短|みじか}い{横|よこ}の{線|せん}がたくさんついているね。JRではない{会社|かいしゃ}の{鉄道|てつどう}は？"),
    ("station_jr", 1, "{駅|えき}", "駅、えき", "rail_tunnel、road_bridge",
     "{線路|せんろ}のとちゅうに{白|しろ}い{四角|しかく}があるね。{電車|でんしゃ}に{乗|の}り{降|お}りするところは？"),
    ("rail_tunnel", 1, "トンネル", "トンネル、とんねる", "station_jr、road_bridge",
     "{線路|せんろ}がとちゅうで{点線|てんせん}になっているね。{山|やま}の{中|なか}を{通|とお}るところは？"),
    ("road_bridge", 1, "{橋|はし}", "橋、はし、道路橋、どうろきょう", "rail_tunnel、station_jr",
     "{両|りょう}はしが{外|そと}に{開|ひら}いた2{本|ほん}の{線|せん}だよ。{川|かわ}の{上|うえ}をわたるところは？"),
    ("road_express", 2, "{高速|こうそく}{道路|どうろ}", "高速道路、こうそくどうろ、高速", "road_national、jr_single",
     "{緑色|みどりいろ}にぬった{太|ふと}い{道路|どうろ}だよ。{車|くるま}が{速|はや}く{走|はし}るための{道路|どうろ}は？"),
    ("road_national", 2, "{国道|こくどう}", "国道、こくどう", "road_express、border_pref",
     "{赤|あか}っぽい{色|いろ}でぬった{道路|どうろ}だよ。{国|くに}が{決|き}めた{大切|たいせつ}な{道路|どうろ}は？"),
    ("subway", 2, "{地下鉄|ちかてつ}", "地下鉄、ちかてつ", "rail_single、rail_tunnel",
     "{点線|てんせん}の{鉄道|てつどう}だよ。{地面|じめん}の{下|した}を{走|はし}る{鉄道|てつどう}は？"),
    ("border_pref", 2, "{都府県界|とふけんかい}", "都府県界、とふけんかい、県境、けんざかい、都道府県の境", "border_city",
     "{点|てん}と{線|せん}をくり{返|かえ}す{太|ふと}い{線|せん}だよ。{県|けん}と{県|けん}の{境|さかい}は？"),
    ("border_city", 2, "{市区|しく}{町村界|ちょうそんかい}", "市区町村界、しくちょうそんかい、市の境、町の境", "border_pref",
     "{点|てん}が2つずつ{入|はい}る{線|せん}だよ。{市|し}や{町|まち}や{村|むら}の{境|さかい}は？"),
    ("dam", 3, "ダム", "ダム、だむ", "gate、waterfall", "{水|みず}をせき{止|と}める{壁|かべ}の{形|かたち}だよ。{川|かわ}の{水|みず}をためるところは？"),
    ("waterfall", 3, "{滝|たき}", "滝、たき", "dam、gate", "{水色|みずいろ}の{帯|おび}に、{点|てん}がならんでいるね。{水|みず}が{高|たか}いところから{落|お}ちるところは？"),
    ("powerline", 3, "{送電線|そうでんせん}", "送電線、そうでんせん、電線", "jr_single、border_city", "{線|せん}の{上|うえ}と{下|した}に、{点|てん}がならんでいるね。{電気|でんき}を{送|おく}る{線|せん}は？"),
    ("rock_cliff", 3, "{岩|いわ}がけ", "岩がけ、いわがけ、岩の崖", "earth_cliff、gravel", "ごつごつした{岩|いわ}がならぶ{形|かたち}だよ。{岩|いわ}でできたがけは？"),
    ("earth_cliff", 3, "{土|つち}がけ", "土がけ、つちがけ、土の崖", "rock_cliff、contour_bold", "{線|せん}に{細|こま}かいとげがついているね。{土|つち}でできたがけは？"),
    ("wetland", 3, "{湿地|しっち}", "湿地、しっち", "gravel、arechi", "{横|よこ}の{短|みじか}い{線|せん}がならんでいるね。じめじめした{土地|とち}は？"),
    ("gravel", 3, "{砂|すな}れき{地|ち}", "砂れき地、されきち、すなれきち、砂利", "wetland、arechi", "{小|ちい}さな{点|てん}がたくさんあるね。{砂|すな}や{小石|こいし}が{広|ひろ}がるところは？"),
    ("contour_bold", 3, "{計|けい}{曲線|きょくせん}（{太|ふと}い{等高線|とうこうせん}）", "計曲線、けいきょくせん、太い等高線", "contour、earth_cliff",
     "{太|ふと}い{等高線|とうこうせん}だよ。{何|なに}という{線|せん}かな？"),
    ("contour", 3, "{主|しゅ}{曲線|きょくせん}（{細|ほそ}い{等高線|とうこうせん}）", "主曲線、しゅきょくせん、細い等高線、等高線、とうこうせん", "contour_bold、earth_cliff",
     "{細|ほそ}い{等高線|とうこうせん}だよ。{何|なに}という{線|せん}かな？"),
    ("height_point", 3, "{標高点|ひょうこうてん}", "標高点、ひょうこうてん", "sankaku、suijun", "{点|てん}のとなりに{数字|すうじ}が{書|か}いてあるね。その{場所|ばしょ}の{高|たか}さを{表|あらわ}すのは？"),
    ("lift", 3, "リフト・ロープウェイ", "リフト、ロープウェイ、ろーぷうぇい、索道、さくどう", "powerline、jr_single", "{線|せん}のとちゅうに、{小|ちい}さなぎざぎざがならんでいるね。ロープにつるした{乗|の}り{物|もの}は？"),
    ("gate", 3, "{水門|すいもん}", "水門、すいもん", "dam、waterfall", "{線|せん}の{両|りょう}はしに、{黒|くろ}い{丸|まる}があるね。{開|あ}けたり{閉|し}めたりして{水|みず}の{流|なが}れを{調整|ちょうせい}するのは？"),
):
    _extra = SYMBOL_EXTRAS.pop(_key)
    SYMBOLS[_key] = dict(step=_level, name=_name, reading=_extra["reading"], forms=_forms, near=_near, hint=_hint,
                         origin=_extra["origin"], svg=_extra["svg"], picture=None)
# 級。step の数字は級（1＝初級、2＝中級、3＝上級）。
SYMBOL_LEVELS = {
    1: "school koukou hospital hoken keisatsu city post fire shrine temple factory hatsuden windmill rojin library museum "
       "shiro shiseki kinenhi onsen jr_single rail_single station_jr rail_tunnel road_bridge gyokou airport ta hatake kuwa cha chikurin arechi",
    2: "koban toudai kaju kouyou shinyou yakuba kankou saiban zeimu entotsu denpa denshou kouwan bochi sankaku suijun "
       "road_express road_national subway border_pref border_city",
    3: "funka denshi koutou yusei saikou sasa yashi haimatsu dam waterfall powerline rock_cliff earth_cliff wetland gravel "
       "contour_bold contour height_point lift gate",
}
for _level, _keys in SYMBOL_LEVELS.items():
    for _key in _keys.split():
        SYMBOLS[_key]["step"] = _level
assert sorted(SYMBOLS) == sorted(key for keys in SYMBOL_LEVELS.values() for key in keys.split())
SYMBOLS["museum"].update(name="{博物館|はくぶつかん}・{美術館|びじゅつかん}", reading="はくぶつかん、びじゅつかん")
SYMBOLS["gyokou"]["forms"] += "、港（漁港）"
# 名人：一覧だけにあった残りの記号（線や面の記号など）。出題は全部の記号。
# ヒントは、なかま（道路・鉄道など）を伝える。まちがいの選択肢は、同じなかまの記号から選ぶ。
_GROUP_TITLES = dict(SYMBOL_GROUPS)
for _key, _extra in SYMBOL_EXTRAS.items():
    _plain = re.sub(r"\{([^|{}]+)\|[^{}]+\}", r"\1", _extra["name"])
    _same = [key for key, item in SYMBOL_EXTRAS.items() if item["group"] == _extra["group"] and key != _key][:3]
    SYMBOLS[_key] = dict(step=4, group=_extra["group"], name=_extra["name"], reading=_extra["reading"],
                         forms="、".join(dict.fromkeys([_plain, re.sub(r"（.*?）", "", _plain), _extra["reading"]])),
                         near="、".join(_same), hint=_GROUP_TITLES[_extra["group"]] + "のなかまの{記号|きごう}だよ。{形|かたち}と{色|いろ}をよく{見|み}てね。",
                         origin=_extra["origin"], svg=_extra["svg"], picture=None)
# 声で答えるとき、ほかの記号と同じ言い方になるもの（「駅」など）は、名人の記号の言い方から外す。
_SAID = {}
for _item in SYMBOLS.values():
    for _form in _item["forms"].split("、"):
        _SAID[_form] = _SAID.get(_form, 0) + 1
for _key in SYMBOL_EXTRAS:
    SYMBOLS[_key]["forms"] = "、".join(form for form in SYMBOLS[_key]["forms"].split("、") if _SAID[form] == 1) or SYMBOLS[_key]["reading"]
SYMBOL_EXTRAS.clear()
SYMBOL_LEVEL_LABELS = {1: "初級", 2: "中級", 3: "上級", 4: "名人"}
# 級ごとのメニュー。初級は前からあるメニューのまま。
SYMBOL_TEST_MENUS = {1: SYMBOL_TEST_MENU, 2: "geography.symbols.intermediate", 3: "geography.symbols.advanced",
                     4: "geography.symbols.master"}
SYMBOL_PREVIOUS_VERSION = SYMBOL_TEST_VERSION
SYMBOL_TEST_VERSION = "geography-symbols-2"
# 「きょうやること」・みまもりの単元。初級→中級→上級→名人の順に進む（本体は next_menu_ids で次の級を出す）。
SYMBOL_LEVEL_KEYS = {1: "beginner", 2: "intermediate", 3: "advanced", 4: "master"}
SYMBOL_MENUS = {}
for _level, _ident in SYMBOL_TEST_MENUS.items():
    _count = sum(1 for item in SYMBOLS.values() if item["step"] <= _level)
    SYMBOL_MENUS[_ident] = {
        "menu_id": _ident, "category_id": "map_symbols" if _level == 1 else f"map_symbols_{_level}",
        "label": "地図記号名人（" + SYMBOL_LEVEL_LABELS[_level] + "）", "category_label": "地図記号名人",
        "difficulty_id": "symbols" if _level == 1 else f"symbols_{_level}", "difficulty_label": SYMBOL_LEVEL_LABELS[_level],
        "difficulty_order": _level, "progression_group_id": "geography.symbols", "symbol_level": _level,
        "skill_ids": ["geography.discovery.symbol"], "mode_options": ["challenge"], "assessment_method": "automatic",
        "estimated_duration_ms": 150_000, "duration_basis": "provisional",
        "question_count_default": SYMBOL_TEST_COUNT, "planned_question_count": SYMBOL_TEST_COUNT,
        "age_min": 1, "age_max": 100, "supports_direct_launch": True, "is_active": True,
        "next_menu_ids": [SYMBOL_TEST_MENUS[_level + 1]] if _level + 1 in SYMBOL_TEST_MENUS else [],
        "selection_instructions": ["出題範囲（" + str(_count) + "個）の地図記号を一覧で見る",
                                   "地図記号を見て、何を表すかを3つから選ぶ（" + str(SYMBOL_TEST_COUNT) + "問）"],
    }

def symbol_component_data():
    return {key: {**item, "forms": item["forms"].split("、"), "near": item["near"].split("、")} for key, item in SYMBOLS.items()}


def build_emblem_records(raw, profile, now=None):
    """県章名人: 県章を見て、3つの都道府県名から選ぶ。"""
    return build_mark_records(raw, profile, now, menu=EMBLEM_TEST_MENU, version=EMBLEM_TEST_VERSION, total=EMBLEM_TEST_COUNT,
        keys=PREFECTURE_INFO, category="japan_emblems", difficulty="emblems", label="県章名人", target_key="prefecture_id",
        skill="emblem", app_version="7.0.0")


def build_symbol_records(raw, profile, now=None, assignment=None):
    """地図記号名人: 地図記号を見て、3つの名前から選ぶ。級の記号は、その級までの記号（中級＝初級＋中級、上級＝全部）。"""
    level = {menu: level for level, menu in SYMBOL_TEST_MENUS.items()}[raw.get("menu")]
    if raw.get("content_version") == SYMBOL_PREVIOUS_VERSION and level == 1:
        # 級を分ける前に始めた回。そのときの記号の決まりのまま受け取る。
        return build_mark_records(raw, profile, now, menu=SYMBOL_TEST_MENU, version=SYMBOL_PREVIOUS_VERSION,
            total=SYMBOL_TEST_COUNT, keys=SYMBOLS, category="map_symbols", difficulty="symbols", label="地図記号名人",
            target_key="symbol_id", skill="symbol", app_version="9.0.0")
    keys = {key for key, item in SYMBOLS.items() if item["step"] <= level}
    # 「きょうやること」から始めた回は、その項目の番号を記録に付ける。
    plan_id = None
    if (raw.get("assignment") and assignment and assignment["plan_item_id"] == raw["assignment"]
            and assignment["menu_id"] == SYMBOL_TEST_MENUS[level] and assignment["content_version"] == SYMBOL_TEST_VERSION):
        plan_id = assignment["plan_item_id"]
    return build_mark_records(raw, profile, now, menu=SYMBOL_TEST_MENUS[level], version=SYMBOL_TEST_VERSION, plan_id=plan_id,
        total=SYMBOL_TEST_COUNT, keys=keys, category="map_symbols" if level == 1 else f"map_symbols_{level}",
        difficulty="symbols" if level == 1 else f"symbols_{level}", label="地図記号名人（" + SYMBOL_LEVEL_LABELS[level] + "）",
        target_key="symbol_id", skill="symbol", app_version="9.1.0")


def build_mark_records(raw, profile, now, *, menu, version, total, keys, category, difficulty, label, target_key, skill, app_version,
                       plan_id=None):
    attempt = UUID(raw["id"])
    lo, hi = parse(raw["started"]), parse(raw["ended"])
    questions, intervals = raw["questions"], raw["intervals"]
    if (attempt.version != 4 or raw.get("content_version") != version
            or raw.get("status") != "completed" or not lo <= hi <= (now or datetime.now(timezone.utc)) + timedelta(minutes=5)
            or not isinstance(questions, list) or len(questions) != total
            or not isinstance(intervals, list) or len(intervals) > 500):
        raise ValueError("invalid mark test")
    events = []

    def add(when, kind, payload, question=None, occurrence=None, segment=None):
        events.append((when, kind, payload, question, occurrence, segment))

    add(lo, "session_started", dict(menu_id=menu, category_id=category,
        difficulty_id=difficulty, planned_question_count=total, mode="challenge",
        settings_snapshot={"activity": category, "question_count": total},
        **({"plan_item_id": plan_id} if plan_id else {})))
    previous, seen, correct = lo, set(), 0
    for index, question in enumerate(questions, 1):
        target, choice, choices = question["target"], question["choice"], question["choices"]
        shown, answered = parse(question["shown"]), parse(question["answered"])
        hinted = question.get("hint") is True
        if (target not in keys or target in seen or not isinstance(choices, list)
                or len(choices) != 3 or len(set(choices)) != 3 or target not in choices
                or any(item not in keys for item in choices) or choice not in choices
                or not previous <= shown <= answered <= hi):
            raise ValueError("invalid mark answer")
        previous = answered
        seen.add(target)
        question_id = menu + "." + target
        occurrence = str(uuid5(attempt, question_id))
        add(shown, "item_presented", dict(presentation_kind="first", parent_occurrence_id=None,
            order=index, answer_exposed_before=False, choice_order=choices), question_id, occurrence)
        correct += int(target == choice)
        add(answered, "response_submitted", dict(response_index=1, response_status="answered",
            assessment_method="automatic", is_correct=target == choice,
            input_method=question.get("input_method") if question.get("input_method") in ("choice", "speech") else "choice",
            response_value={"choice_id": choice, target_key: target, "skill": skill},
            support_before_response={"hint_count": int(hinted), "explanation_seen": False, "answer_seen": False,
                                     "worked_example_seen": False, "parent_help": False},
            answer_latency_ms=int((answered - shown).total_seconds() * 1000)), question_id, occurrence)
    previous = lo
    for index, pair in enumerate(intervals):
        a, b = map(parse, pair)
        duration = round((b - a).total_seconds() * 1000)
        if not previous <= a < b <= hi or duration > 180_000:
            raise ValueError("invalid mark interval")
        previous = b
        add(b, "time_interval_closed", dict(start_at=iso(a), end_at=iso(b), active_ms=duration,
            timing_quality="complete", phase="other"), segment=str(uuid5(attempt, f"interval:{index}")))
    add(hi, "session_ended", dict(status="completed", answered_count=total, first_correct_count=correct))
    records = []
    for sequence, (when, kind, payload, question, occurrence, segment) in enumerate(
            sorted(events, key=lambda event: event[0]), 1):
        event = dict(schema_version=1, source_app=SOURCE, profile_id=profile, attempt_id=str(attempt),
            event_id=str(uuid5(attempt, f"event:{sequence}")), app_version=app_version,
            content_version=version, event_type=kind, occurred_at=iso(when), sequence=sequence,
            question_id=question, occurrence_id=occurrence, segment_id=segment, payload=payload)
        event["event_hash"] = hashlib.sha256(json.dumps(event, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        records.append(event)
    medal = dict(source_app=SOURCE, profile_id=profile, attempt_id=str(attempt), category_key=category,
        category_label=label, stamp_char="地", reading="ち", difficulty=difficulty,
        correct_count=correct, total_count=total, grade=medal_grade(correct, total), finished_at=iso(hi))
    return records, medal


def build_records(raw, profile, assignment=None, now=None):
    if raw.get("menu") in SYMBOL_TEST_MENUS.values():
        return build_symbol_records(raw, profile, now, assignment)
    if raw.get("menu") == EMBLEM_TEST_MENU:
        return build_emblem_records(raw, profile, now)
    if raw.get("menu") == REGION_TEST_MENU:
        return build_region_records(raw, profile, now)
    if raw.get("menu") in LEGACY_MENUS:
        return build_legacy_records(raw, profile, assignment, now)
    attempt = UUID(raw["id"])
    content_version = raw.get("content_version", PREVIOUS_VERSION)
    if content_version == LEVEL_VERSION:
        menu = LEVEL_MENUS[raw["menu"]]
    elif content_version == VERSION:
        menu = MENUS[raw["menu"]]
    elif content_version == THREE_QUESTION_VERSION:
        menu = THREE_QUESTION_MENUS[raw["menu"]]
    elif content_version == PREVIOUS_VERSION:
        menu = PREVIOUS_MENUS[raw["menu"]]
    elif content_version in (TWO_QUESTION_VERSION, DESCRIPTIVE_VERSION, ARCHIVE_VERSION):
        menu = TWO_QUESTION_MENUS[raw["menu"]]
    else:
        raise ValueError("unknown quiz version")
    pid = raw["pref"]
    status = raw["status"]
    lo, hi = parse(raw["started"]), parse(raw["ended"])
    total = menu["planned_question_count"]
    items = raw["questions"]
    if (attempt.version != 4 or pid not in menu["prefectures"] or status not in ("completed", "abandoned")
            or not isinstance(items, list) or len(items) > total or lo > hi
            or hi > (now or datetime.now(timezone.utc)) + timedelta(minutes=5)):
        raise ValueError("invalid attempt")
    events = []

    def add(kind, when, payload, question=None, occurrence=None, segment=None):
        events.append((when, kind, payload, question, occurrence, segment))

    start = dict(menu_id=menu["menu_id"], category_id=menu["category_id"], difficulty_id=menu["difficulty_id"],
                 planned_question_count=total, mode="challenge", prefecture_id=pid,
                 settings_snapshot={"activity": "prefecture_discovery", "question_count": total, "explored_before_quiz": True,
                                    **({"level": menu["level"]} if "level" in menu else {})})
    if (assignment and raw.get("assignment") == assignment["plan_item_id"]
            and menu["menu_id"] == assignment["menu_id"] and assignment["content_version"] == content_version):
        start["plan_item_id"] = assignment["plan_item_id"]
    add("session_started", lo, start)
    opened = set()
    placed = False
    previous = lo
    actions = raw["actions"]
    if not isinstance(actions, list) or len(actions) > 200:
        raise ValueError("invalid map activity")
    for action in actions:
        at = parse(action["at"])
        if not previous <= at <= hi:
            raise ValueError("invalid action time")
        previous = at
        kind = action["type"]
        data = {"prefecture_id": pid}
        if kind == "placement" and not placed:
            target = action.get("target")
            if target is not None and target not in PREFECTURES:
                raise ValueError("invalid drop")
            placed = target == pid
            add("learning_activity", at, {**data, "activity": "map_placement",
                "selected_prefecture_id": target, "is_correct": placed})
        elif kind == "hint" and not placed:
            add("support_used", at, {**data, "support_type": "hint", "hint_step": 1})
        elif kind == "zoom" and not placed:
            add("learning_activity", at, {**data, "activity": "map_zoom"})
        elif kind == "explore" and placed and action.get("feature") in FEATURE_KEYS:
            feature = action["feature"]
            if feature not in opened:
                opened.add(feature)
                add("learning_activity", at, {**data, "activity": "prefecture_feature_opened", "feature": feature})
        else:
            raise ValueError("invalid activity")
    if content_version == LEVEL_VERSION:
        # Every tab shown at this level except the capital tab must be opened before the quiz.
        needed = set(DISCOVERY[pid]["level_tabs"][menu["level"]]) - {"capital"}
    else:
        needed = {"capital", "land", "industry"}
    if items and (not placed or (content_version != ARCHIVE_VERSION and not needed <= opened)):
        raise ValueError("exploration missing")

    correct = answered = 0
    if content_version == PREVIOUS_VERSION:
        sources = previous_discovery_questions(pid)
    elif content_version == ARCHIVE_VERSION:
        sources = [dict(id=ident, correct="0", skill=skill)
                   for ident, skill in zip(ARCHIVE_QUESTIONS_V3[pid], ARCHIVE_QUESTION_SKILLS, strict=True)]
    elif content_version == DESCRIPTIVE_VERSION:
        sources = [dict(id=f"geography.discovery.{pid}.exam.{index}", correct="0", skill=skill)
                   for index, skill in enumerate(("industry", "reasoning"), 1)]
    elif content_version == TWO_QUESTION_VERSION:
        sources = EXAM_QUESTIONS[pid]
    else:
        sources = DISCOVERY[pid]["questions"]
    for index, item in enumerate(items):
        if content_version == LEVEL_VERSION:
            question = level_question(pid, menu["level"], index, item.get("id"))
        elif content_version == VERSION:
            question = quiz_question(pid, index, item.get("id"))
        elif content_version == THREE_QUESTION_VERSION:
            question = quiz_question(pid, index, item.get("id"), THREE_QUESTION_SKILLS)
        else:
            question = sources[index]
        at = parse(item["shown"])
        options = item["options"]
        if (not previous <= at <= hi or item["id"] != question["id"]
                or not isinstance(options, list) or len(options) != 3 or set(options) != {"0", "1", "2"}):
            raise ValueError("invalid question")
        occur = str(uuid5(attempt, question["id"]))
        add("item_presented", at, dict(presentation_kind="first", parent_occurrence_id=None, order=index+1,
            answer_exposed_before=question["id"].rsplit(".", 1)[-1] != "evidence",
            choice_order=options), question["id"], occur)
        choice = item.get("choice")
        previous = at
        if choice is None:
            if status == "completed" or index != len(items)-1:
                raise ValueError("incomplete question")
            continue
        when = parse(item["answered"])
        if choice not in options or not at <= when <= hi:
            raise ValueError("invalid answer")
        method = item.get("input_method", "choice")
        if method not in ("choice", "speech"):
            raise ValueError("invalid answer input method")
        previous = when
        right = choice == question["correct"]
        correct += int(right)
        answered += 1
        add("response_submitted", when, dict(response_index=1, response_status="answered",
            assessment_method="automatic", is_correct=right, input_method=method,
            response_value={"choice_id": choice, "prefecture_id": pid, "skill": question["skill"]},
            support_before_response={"hint_count": 0, "explanation_seen": False, "answer_seen": False,
                "worked_example_seen": False, "parent_help": False},
            answer_latency_ms=int((when-at).total_seconds()*1000)), question["id"], occur)
    if status == "completed" and answered != total:
        raise ValueError("invalid completion")

    previous = lo
    intervals = raw["intervals"]
    if not isinstance(intervals, list) or len(intervals) > 500:
        raise ValueError("invalid intervals")
    for index, pair in enumerate(intervals):
        a, b = map(parse, pair)
        duration = round((b-a).total_seconds()*1000)
        if not previous <= a < b <= hi or duration > 180_000:
            raise ValueError("invalid interval")
        previous = b
        add("time_interval_closed", b, dict(start_at=iso(a), end_at=iso(b), active_ms=duration,
            timing_quality="complete", phase="other"), segment=str(uuid5(attempt, f"interval:{index}")))
    add("session_ended", hi, dict(status=status, answered_count=answered, first_correct_count=correct, prefecture_id=pid))
    records = []
    for sequence, (when, kind, payload, question, occurrence, segment) in enumerate(
            sorted(events, key=lambda e:e[0]), 1):
        event = dict(schema_version=1, source_app=SOURCE, profile_id=profile, attempt_id=str(attempt),
            event_id=str(uuid5(attempt, f"event:{sequence}")),
            app_version={PREVIOUS_VERSION:"2.0.0", ARCHIVE_VERSION:"3.0.0",
                         DESCRIPTIVE_VERSION:"4.0.0", TWO_QUESTION_VERSION:"5.0.0",
                         THREE_QUESTION_VERSION:"6.0.0", VERSION:"7.0.0",
                         LEVEL_VERSION:"8.0.0"}[content_version],
            content_version=content_version,
            event_type=kind, occurred_at=iso(when), sequence=sequence, question_id=question,
            occurrence_id=occurrence, segment_id=segment, payload=payload)
        event["event_hash"] = hashlib.sha256(json.dumps(event, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        records.append(event)
    medal = None if status != "completed" else dict(
        source_app=SOURCE, profile_id=profile, attempt_id=str(attempt), category_key=menu["category_id"],
        category_label=PREFECTURES[pid]["name"]+"の発見", stamp_char="地", reading="ち", difficulty=menu["difficulty_id"],
        correct_count=correct, total_count=total, grade="gold" if correct == total else "silver", finished_at=iso(hi))
    return records, medal


# Streamlitのカスタムコンポーネント。配布時の追加ファイルは不要。
FRONTEND_HTML = r'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>日本地図パズル</title>
<style>
:root{color-scheme:light;--ink:#153d3a;--muted:#49645e;--paper:#f8f8ea;--panel:#fffef5;--edge:#bfd3c6;--dark:#12624b;--sea:#d9efef;--piece:#ffc870;--win:#83c6a2;font:16px/1.55 "Hiragino Sans","Noto Sans CJK JP",system-ui,sans-serif;color:var(--ink)}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--paper);padding:clamp(12px,3vw,32px);border-radius:22px}
header{display:grid;justify-items:start;gap:12px;padding-bottom:12px;border-bottom:1px solid var(--edge)}
header{grid-template-columns:1fr auto}
@media(max-width:540px){header{grid-template-columns:1fr}}
.subject{font-size:.85rem;color:var(--dark);font-weight:750;letter-spacing:.08em}
h1{font-size:clamp(1.65rem,5vw,2.6rem);letter-spacing:.035em;line-height:1.2;margin:5px 0 0}
h2{margin:0 0 12px;font-size:1.25rem}
a{color:var(--dark)}
button{min-height:42px;border:1px solid var(--dark);background:var(--dark);color:white;border-radius:11px;padding:7px 13px;font:inherit;font-weight:700;cursor:pointer}
button:focus-visible,#map:focus-visible,a:focus-visible{outline:3px solid #a76400;outline-offset:3px}
button:disabled{cursor:default}
.secondary{background:var(--panel);color:var(--dark);border-color:var(--edge)}
.sync{display:flex;align-items:center;gap:8px;min-height:36px;color:var(--muted);font-size:.79rem}
.sync button{font-size:inherit;min-height:32px;padding:4px 9px;background:var(--panel);color:var(--dark);border-color:var(--edge)}
#courses{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:16px}
#courses button{text-align:center;background:var(--panel);color:var(--ink);border-color:var(--edge);min-height:54px;padding:6px 4px}
.menu-title{font-size:1.15rem;margin:0 0 8px}
.menu-title small{font-size:.78rem;color:var(--muted);font-weight:600;margin-left:6px}
.challenge-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
button.challenge{display:flex;align-items:center;gap:6px;text-align:left;background:#eef6f0;color:var(--ink);border-color:var(--edge);min-height:64px;padding:6px 8px}
button.challenge b{display:block;font-size:.92rem;white-space:nowrap}
button.challenge small{display:block;color:var(--muted);font-weight:500;font-size:.75rem}
.challenge-icon{font-size:1.3rem;line-height:1}
#emblem-test-figure{margin:0;display:grid;place-items:center;min-height:150px;background:#fffef5;border:1px solid var(--edge);border-radius:12px;padding:10px}
#emblem-test-image{display:block;max-width:min(220px,80%);max-height:150px;object-fit:contain}
#emblem-test-figure.symbols{display:flex;align-items:center;justify-content:center;gap:14px}
#symbol-test-image,#symbol-test-picture{margin:0;text-align:center;color:var(--muted);font-size:.8rem}
#symbol-test-image svg,#symbol-test-picture svg{display:block;width:124px;height:124px;margin:0 auto}
.symbol-list-note{margin:0 0 8px;font-size:.9rem;line-height:2}
.symbol-list-actions{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 12px}
.symbol-level-starts{display:flex;flex-wrap:wrap;gap:8px;width:100%}
#symbol-list h3{margin:12px 0 6px;font-size:1rem;line-height:2}
#symbol-list h3 small{display:block;color:var(--muted);font-weight:500;font-size:.8rem}
#symbol-list details{margin:6px 0;border:1px solid var(--edge);border-radius:12px;background:var(--panel);padding:0 8px}
#symbol-list summary{min-height:48px;padding:8px 4px;font-weight:700;line-height:2;cursor:pointer}
#symbol-list details[open]{padding-bottom:10px}
#symbol-list rt{font-size:.55em}
.symbol-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(100px,1fr));grid-auto-flow:dense;gap:8px}
.symbol-grid button{display:grid;justify-items:center;align-content:space-between;gap:4px;min-width:0;padding:8px 2px;background:#fffef5;color:var(--ink);border-color:var(--edge);font-size:.88rem;line-height:1.9;overflow-wrap:anywhere;text-wrap:balance}
.symbol-grid button svg{display:block;width:58px;height:58px}
.symbol-grid button[aria-expanded=true]{background:#fff1d6;border-color:#8a5b19}
.symbol-detail{grid-column:1/-1;display:flex;align-items:center;gap:12px;padding:10px;background:#fffef5;border:2px solid #8a5b19;border-radius:12px}
.symbol-detail svg{flex:none;display:block;width:92px;height:92px}
.symbol-detail p{margin:0;line-height:2.1}
#symbol-test-arrow{color:var(--muted);font-size:1.5rem}
#symbol-test-picture[hidden],#symbol-test-arrow[hidden],#symbol-test-image[hidden]{display:none}
#emblem-test-hint-text rt,#emblem-test-meaning rt{font-size:.55em}
.symbols-text{line-height:2.1!important}
#emblem-test-hint-text,#emblem-test-meaning{margin:6px 0;font-size:.9rem;line-height:1.55}
#assigned-course button{background:#e5f2e9;color:var(--ink);text-align:left}
#assigned-course small{display:block;color:var(--muted);font-weight:500}
#courses small{display:block;color:var(--muted);font-weight:500;font-size:.7rem}
#region-study{margin-bottom:14px;padding-bottom:12px;border-bottom:1px solid var(--edge)}
#region-test-start{display:flex;align-items:center;gap:12px;text-align:left}
#region-test-start small{color:var(--muted);font-weight:500}
.region-test-grid{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:12px;align-items:start}
#region-test-prompt{margin:0 0 8px;font-size:clamp(1.05rem,3vw,1.3rem)}
#region-test-map{display:block;width:100%;height:auto;max-height:min(54dvh,420px)}
#region-test-map path{fill:#fbfaf0;stroke:#829c8e;stroke-width:.7;vector-effect:non-scaling-stroke}
#region-test-map .region-target{fill:#ffbb4c;stroke:#895013;stroke-width:1.2}
#region-test-map .region-inset{fill:none;stroke:#668c8b;stroke-width:1.4;stroke-dasharray:5 4}
#region-test-map text{fill:#365e54;font-size:20px}
#region-test-choices{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:0;padding:0;list-style:none}
#region-test-choices li{display:grid;place-items:center;min-height:42px;min-width:0;padding:4px 2px;text-align:center;
 background:var(--panel);border:1px solid var(--edge);border-radius:11px;font-weight:700;white-space:nowrap}
#emblem-test-figure.symbols + #region-test-map-frame + div #region-test-choices li{white-space:normal;line-height:1.9;overflow-wrap:anywhere;text-wrap:balance}
#region-test-choices .region-correct{background:#dcefdf;border-color:#317951;color:#155238}
#region-test-choices .region-incorrect{background:#fce7df;border-color:#a9442e;color:#812f1e}
#region-test-voice p{margin:5px 0;color:var(--muted);font-size:.85rem}
#region-test-feedback{margin:6px 0;font-weight:700}
.voice-answer{margin:6px 0;color:var(--muted);font-size:.88rem;overflow-wrap:anywhere}
.voice-answer strong{color:var(--ink)}
#region-test-choices li.voice-candidate,#choices li.voice-candidate{border-color:#8a5b19;background:#fff1d6}
.region-test-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
@media(max-width:640px){
 .region-test-grid{grid-template-columns:1fr;gap:7px}
 #region-test-map{max-height:min(40dvh,280px)}
 #region-test-choices li{font-size:.85rem}
}
.progress,.actions{display:flex;justify-content:space-between;gap:12px;align-items:center}
.instruction{font-weight:750;margin:10px 0 6px}
.play{display:grid;grid-template-columns:145px minmax(0,1fr);gap:12px}
.tray{display:flex;flex-direction:column;gap:7px}
.map-controls{display:flex;flex-direction:column;gap:7px}
#piece{display:grid;width:100%;justify-items:center;background:#fff3d7;border-color:#ae6a21;color:#653d15;touch-action:none;user-select:none;cursor:grab}
#piece[aria-pressed=true]{background:#ffdf9e}
#piece:disabled{opacity:.6}
#pieceImage{display:block;width:100%;height:96px;overflow:visible;pointer-events:none}
#resume,#assigned-course{margin:0 0 10px}
.region-heading{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:9px}
.region-heading h2{margin:0 0 8px}
#board-label{font-weight:750;font-size:.85rem;color:var(--muted)}
#placement-recall{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;margin:6px 0 10px}
#placement-recall h2{margin:0;font-size:clamp(1.1rem,3vw,1.45rem)}
#placement-map.is-placed{grid-template-columns:1fr}
#placement-map.is-placed #map{cursor:default}
#placement-map.is-placed #inset text{display:none}
.menu-extra{display:flex;gap:8px;flex-wrap:wrap}
#courses button{text-align:left}
/* 地方ごとに 初級・中級・上級 をえらぶ */
#courses{grid-template-columns:1fr;gap:6px}
.area-row{display:grid;grid-template-columns:minmax(4.6em,.9fr) repeat(3,minmax(0,1fr));gap:6px;align-items:stretch}
.area-name{display:flex;flex-direction:column;justify-content:center;padding:2px 2px 2px 4px;min-width:0}
.area-name b{font-size:1rem;line-height:1.25;white-space:nowrap}
.area-name small{font-size:.68rem}
#courses .area-row button{text-align:center;min-height:48px;padding:4px 2px;font-size:.9rem;line-height:1.25}
#courses .area-row button small{font-size:.66rem;white-space:nowrap}
#courses .area-row button.level-locked{background:#f2f1ea;color:#8a8a80;border-style:dashed}
#courses .area-row .cm-graduation-badge{display:block;margin:0;font-size:.7rem}
.national-courses{display:contents}
.level-hint,.menu-title small{word-break:keep-all;overflow-wrap:anywhere}

#piecePath,#ghost{stroke-linejoin:round;vector-effect:non-scaling-stroke}
#ghost{fill:var(--piece);stroke:#824712;stroke-width:1.25}
.map-frame{background:var(--sea);border:1px solid #98c3c5;border-radius:13px;display:grid;place-items:center;overflow:hidden}
#map{width:100%;display:block;max-height:520px;cursor:crosshair;user-select:none}
#outlines path{fill:#f6edcf;stroke:#547770;stroke-width:.7;stroke-linejoin:round;vector-effect:non-scaling-stroke}
#outlines path:nth-child(2n){fill:#f3e5bc}
#outlines path.found{fill:var(--win);stroke:#184d37;stroke-width:1.6}
#outlines path.hinted{fill:#fad590;stroke:#a45f1c;stroke-width:2.2}
#outlines path.keyboard{stroke:#103d69;stroke-width:3}
#inset rect{stroke:#73969a;stroke-dasharray:4 3;fill:#cce5e5}
#inset text{fill:#315459;font-weight:700;font-size:12px}
#feedback{color:#264f45;margin:8px 0}
#choices{display:grid;grid-template-columns:1fr;gap:6px;margin:8px 0;padding:0;list-style:none}
#choices li{background:var(--panel);color:var(--ink);border:1px solid var(--edge);
  border-radius:8px;padding:6px 10px;overflow-wrap:anywhere}
#choices .answer{border-color:var(--dark);background:#dcf0e0}
#choices .incorrect{border-color:#a9442e;background:#fce8dd}
#quiz-voice{margin:10px 0}
#quiz-format,#quiz-voice-status{margin:4px 0;color:var(--muted);font-size:.9rem}
#quiz-voice-status:empty{display:none}
footer{margin-top:13px;padding-top:8px;border-top:1px solid var(--edge);font-size:.72rem;color:var(--muted)}
@media(max-width:540px){
 .play{grid-template-columns:1fr;gap:5px}
 .tray{flex-direction:row;align-items:center}
 #piece{width:auto;grid-template-columns:70px 1fr;align-items:center;padding:2px 6px;font-size:.74rem;white-space:nowrap}
 #pieceImage{height:58px}
 .map-controls{flex-direction:row;margin-left:auto;gap:4px}
 .map-controls button{min-height:40px;padding:4px;font-size:.72rem}
}
#age-label{display:block;margin:0 0 8px;color:var(--muted)}
#age{font:inherit;border:1px solid var(--edge);border-radius:8px;padding:6px;color:var(--ink);background:var(--panel)}
#phase-explore,#phase-quiz{margin-top:12px}
#pref-name,#quiz-prompt{margin:0 0 5px;font-size:clamp(1.2rem,3vw,1.7rem)}
#pref-capital,#quiz-name{margin:0 0 6px;color:var(--muted);font-weight:700}
.voice-tools{display:flex;flex-wrap:wrap;column-gap:14px;align-items:center;justify-content:flex-end}
.voice-tools label{display:inline-flex;align-items:center;gap:7px;min-height:44px;color:var(--muted);font-size:.85rem;cursor:pointer}
.voice-tools input{accent-color:var(--dark)}
#voice-toggle{width:18px;height:18px}
#voice-volume{width:clamp(82px,16vw,180px);height:28px;margin:0}
#voice-volume-value{min-width:3.4em;text-align:right;font-variant-numeric:tabular-nums}
#voice-speed{min-height:36px;font:inherit;font-size:.85rem;border:1px solid var(--edge);border-radius:8px;background:var(--panel);color:var(--ink);padding:2px 6px}
/* 説明を読み上げている間は、画面の操作（次へ・タブ・地図）を止める。音量・速さ・読み上げのON/OFFは使える。 */
body.speech-locked #game,body.speech-locked #region-test{pointer-events:none}
body.speech-locked #game button,body.speech-locked #region-test button{opacity:.55}
#speech-lock-note{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:20;margin:0;padding:6px 14px;border-radius:999px;background:#1f2f4d;color:#fff;font-size:.85rem;font-weight:700;box-shadow:0 2px 8px #0003}
@media(max-width:540px){.voice-tools{justify-content:flex-start}}
.discovery-map{background:linear-gradient(#d0ecea,#e4f4f0);border:1px solid #94bcbb;border-radius:13px;overflow:hidden}
#phase-explore{--explanation-accent:#8b4e23}
#fact-map{display:block;width:100%;height:auto;max-height:428px}
.neighbor-shape{fill:#f3f4e8;stroke:#9ab8ae;stroke-width:.85;vector-effect:non-scaling-stroke}
.neighbor-name{font-size:16px;font-weight:600;fill:#6a8077;paint-order:stroke;
  stroke:#f8fbef;stroke-width:3;stroke-linejoin:round}
#fact-neighbors,#fact-neighbor-names{pointer-events:none}
#nearby-prefectures{margin:5px 0 2px;color:#365e54;font-size:.78rem}
#nearby-prefectures span{display:inline-block;margin-right:.85em}
#fact-shape{fill:#e8eed8;stroke:#427266;stroke-width:1.3;vector-effect:non-scaling-stroke}
.capital-point circle{fill:#fffdf3;stroke:#496358;stroke-width:1.3}
.capital-point text{fill:#254f43}
.capital-point .capital-name{fill:var(--explanation-accent);font-size:19px;font-weight:850;paint-order:stroke;stroke:#fffef4;stroke-width:3.5;stroke-linejoin:round}
.sea-name{fill:#607e85;font-size:15px;font-weight:650;paint-order:stroke;stroke:#dff4f3;stroke-width:3;pointer-events:none}
.sea-name.bay-name{font-size:12px}
.industry-shortcuts{display:grid;gap:5px}
#fact-land-extent{pointer-events:none;stroke-width:1.4;stroke-linejoin:round;stroke-linecap:round;
  vector-effect:non-scaling-stroke}
#fact-land-extent.land-area{fill:#f4b65b;fill-opacity:.62;stroke:#a66629}
#fact-land-extent.land-water{fill:#efa04b;fill-opacity:.88;stroke:#974d20;stroke-width:2}
#fact-land-extent.land-coast{fill:none;stroke:#a66629;stroke-width:4}
#fact-land-extent.map-river{stroke:#2d77ab;stroke-width:2.15}
#fact-land-extent.map-river.selected{stroke:#024774;stroke-width:3.65}
.place-reference.primary-land{font-size:17px;font-weight:850;fill:var(--explanation-accent)}
#fact-title,#industry-name{color:var(--explanation-accent)}
.place-reference.secondary-land{fill:#587970}
#fact-map-panel.has-industry-shortcuts{display:grid;grid-template-columns:minmax(0,1fr) clamp(176px,31%,300px);
  gap:3px;align-items:start}
#fact-map-panel.has-industry-shortcuts #fact-map{max-height:none}
#map-industry-shortcuts{padding:5px;grid-template-columns:repeat(2,minmax(0,1fr));align-content:start}
#map-industry-shortcuts button[aria-pressed=true]{background:#fff4de;border-color:#a15a29;color:var(--ink)}
#map-industry-shortcuts button{display:block;width:100%;min-height:44px;padding:6px;border:1px solid var(--edge);
  background:transparent;color:var(--ink);border-radius:4px;text-align:left}
@media(max-width:540px){
  #fact-map-panel.has-industry-shortcuts{grid-template-columns:minmax(0,1fr)}
  #map-industry-shortcuts{grid-template-columns:repeat(auto-fit,minmax(min(84px,100%),1fr))}
}
.map-production-region{fill:#eab971;fill-opacity:.20;stroke:#a67747;stroke-width:1}
.map-production-region.active{fill:#f2a346;fill-opacity:.75;stroke:#8e481b;stroke-width:1.9}
.production-marker text{fill:#70421c;font-weight:800;pointer-events:none}
.production-marker{cursor:pointer}
.production-marker circle{fill:#fffef4;stroke:#9b632d;stroke-width:1.15}
.map-leader{stroke:#776650;stroke-width:1.5;pointer-events:none;vector-effect:non-scaling-stroke}
.map-leader-dot{fill:#776650;pointer-events:none}
.terrain-context #fact-land-extent.land-area,.terrain-context #fact-land-extent.land-water{fill:#93bc99;fill-opacity:.56;stroke:#567c62}
.terrain-context #fact-land-extent.land-coast{stroke:#567c62}
.terrain-context .place-reference{fill:#285844}
.terrain-context .place-reference.river-name{fill:#174f79}
.terrain-context .place-reference.peak-name{fill:#34584a}
.production-marker.active circle{fill:#f9d08d;stroke:#8d461c;stroke-width:2}
.map-peak[role=button],.river-hit{cursor:pointer}
.map-river{fill:none;stroke:#2d77ab;stroke-width:2.15;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.map-river.selected{stroke:#024774;stroke-width:3.65}
.river-hit{fill:none;stroke:transparent;stroke-width:16;pointer-events:stroke;vector-effect:non-scaling-stroke}
.map-peak circle{fill:#fff9ec;stroke:none;opacity:.82}
.map-peak .peak-back{fill:#77958c;stroke:#355b53;stroke-width:.8}
.map-peak .peak-front{fill:#427d65;stroke:#264f40;stroke-width:1;stroke-linejoin:round}
.map-peak .peak-snow{fill:#fffdf4}
.map-peak.selected circle{fill:#f2d4a7;stroke:#785b36;stroke-width:1.5}
#fact-map [tabindex]:focus-visible{outline:2px solid #aa6522;outline-offset:2px}
#relief-controls{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
#relief-controls button{font-size:.83rem;min-height:38px}
#relief-controls .relief-river{color:#155982}
#relief-controls .relief-peak{color:#674371}
#relief-controls button[aria-pressed=true]{background:#e7f0eb;border-color:#617c71}
.industry-icon{fill:none;stroke:#504333;stroke-width:1.3;stroke-linecap:round;stroke-linejoin:round;pointer-events:none}
.map-key{display:flex;flex-wrap:wrap;gap:6px 15px;margin:8px 0 2px;color:#2b5147;font-size:.83rem}
.map-key span{display:inline-flex;gap:6px;align-items:center}
.map-key svg{width:21px;height:21px}
.emblem-card{display:flex;align-items:center;gap:12px;margin:8px 0 4px;padding:8px 12px;background:#fffef5;border:1px solid var(--edge);border-radius:11px}
.emblem-card img,#quiz-image{display:block;width:auto;height:auto;max-width:120px;max-height:80px;object-fit:contain}
.emblem-card p{margin:0;font-weight:700;color:var(--ink)}
.emblem-card #pref-emblem-meaning{margin:3px 0 2px;font-weight:500;font-size:.88rem;line-height:1.5}
.emblem-card a{color:#6b7c75;font-size:.72rem}
#quiz-image{max-width:150px;max-height:96px;margin:4px 0 6px}
.map-note{margin:0;color:var(--muted);font-size:.73rem}
 .place-reference{font-size:12px;font-weight:750;fill:#386252;paint-order:stroke;stroke:#fbfff4;stroke-width:3;pointer-events:none}
#medal-dialog{width:min(360px,calc(100% - 30px));padding:18px;border:1px solid var(--edge);border-radius:19px;background:#fffef6;color:var(--ink);text-align:center;box-shadow:0 12px 40px #18362e45}
#medal-dialog::backdrop{background:#18362e78}
body:has(#medal-dialog[open]){min-height:365px}
.medal-stamp{box-sizing:border-box;display:grid;place-content:center;gap:0;width:106px;height:106px;margin:8px auto;border:5px double;border-radius:50%;line-height:1.12;box-shadow:inset 0 6px 13px #ffffffa1,0 6px 14px #10283022}
.medal-stamp.gold{background:radial-gradient(circle at 28% 18%,#fff9cf,#f5d361 49%,#c38d1d);border-color:#bd8c26;color:#69470a}
.medal-stamp.silver{background:radial-gradient(circle at 28% 18%,#fff,#d8e0e8 53%,#9aa8b8);border-color:#9aa9b8;color:#3d5266}
.medal-stamp.bronze{background:radial-gradient(circle at 28% 18%,#fff3e2,#d99c6e 53%,#a4653d);border-color:#ad7044;color:#60391e}
.medal-stamp.white{background:radial-gradient(circle at 28% 18%,#fff,#f8f9fb 53%,#d7dde2);border-color:#aebdc5;color:#4c5b6a}
.medal-stamp b{font-size:37px}
#medal-status,#result-sync,#region-test-sync{color:var(--muted);font-size:.85rem}
.feature-keys{display:flex;flex-wrap:wrap;gap:6px;padding:8px 0}
.feature-keys button[aria-pressed=true]{background:#e5f2e9;border-color:var(--dark)}
.fact,#quiz-feedback{background:#fffef5;border:1px solid var(--edge);padding:9px 13px;margin:4px 0 12px;border-radius:11px}
#land-stories,#industry-stories{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:8px;margin-top:10px}
#relief-list-title{margin-top:8px;font-weight:700}
.feature-photo{margin:10px 0 0}.feature-photo img{display:block;width:100%;max-height:280px;object-fit:contain;background:#eef3ef;border-radius:10px}.feature-photo figcaption{font-size:.8rem;color:#55665f;margin-top:4px}.feature-photo figcaption a{color:#6b7c75;font-size:.72rem}
.local-story{padding:9px 11px;background:#edf5e9;border-radius:9px}
#choices .choice-reading{display:block;font-size:.78rem;font-weight:400;color:#55665f}
/* 地図のすぐ下に、いま選んでいる地形・産業の写真と説明だけを出す */
#land-stories,#industry-stories{grid-template-columns:minmax(0,1fr)}
#land-stories .local-story:not(.active),#industry-stories .local-story:not(.active){display:none}
#explore-fact{margin-top:8px}
@media(max-width:540px){#explore-fact .feature-photo img{max-height:210px}}
.local-story.active{background:#fff4de;box-shadow:inset 0 0 0 2px #a15a29}
.local-story h4{margin:0;color:#214f41;font-size:1.05rem}
.local-story .story-pick{min-height:0;padding:2px 0;border:0;background:none;color:inherit;
  font:inherit;text-align:left;text-decoration:underline;text-underline-offset:3px}
.local-story .story-pick:hover{color:var(--explanation-accent)}
.local-story p{margin:4px 0}
.local-story .story-category,#pref-capital.supplement,
  #map-caption,#nearby-prefectures,.map-key{color:#526f66;font-size:.82rem}
#map-caption:empty{display:none}
.local-story a{display:inline-block;padding:3px 0;color:#47685e;font-size:.82rem}
.fact h3,.fact p{margin:0 0 6px}
#start-quiz:disabled{opacity:.5}
.actions{margin-top:14px}
.level-tabs{display:flex;gap:8px;margin:6px 0 4px}
.level-tabs button{flex:1;min-height:44px}
.level-tabs button[aria-pressed="true"]{background:#2f7d5b;color:#fff;border-color:#2f7d5b}
.level-hint{margin:2px 0 8px;font-size:.9em;color:#6b5a3a}
.map-route{fill:none;stroke:#8a6bb3;stroke-width:3;stroke-linecap:round;stroke-linejoin:round;opacity:.45}
.map-route.active{stroke:#6b3fa6;stroke-width:5;opacity:.95}
.map-extra circle{fill:#fff;stroke:#2f7d5b;stroke-width:2}
.map-extra.selected circle{fill:#2f7d5b}
.map-extra text{fill:#2f7d5b;font-weight:800}
.map-extra.selected text{fill:#fff}
</style>
<style>.cm-graduation-badge{display:inline-block;color:#a12e61;font-weight:800;margin:.2rem .4rem}
.cm-graduation-complete:disabled{color:#5b3c4b!important;opacity:.9!important;cursor:default}
</style></head>
<body>
<header>
  <div><div class="subject">ちょこまな　しゃかい・ちり</div><h1>日本地図パズル</h1></div>
  <div class="voice-tools">
    <label><input type="checkbox" id="voice-toggle" checked><span id="voice-label">自動読み上げ</span></label>
    <label for="voice-volume">音量 <input type="range" id="voice-volume" min="0" max="100" step="1" value="100">
      <output id="voice-volume-value" for="voice-volume">100%</output>
    </label>
    <label for="voice-speed">速さ <select id="voice-speed"></select></label>
  </div>
</header>
<p id="speech-lock-note" role="status" hidden>🔊 <ruby>説明<rt>せつめい</rt></ruby>を <ruby>聞<rt>き</rt></ruby>いてね</p>
<div class="sync"><output id="connection">学習記録を準備中…</output><button id="retry" hidden>再接続・同期</button></div>
<main>
  <section id="menu" hidden>
    <section id="region-study" aria-labelledby="region-study-title">
      <h2 id="region-study-title" class="menu-title">チャレンジ</h2>
      <div class="challenge-grid">
        <button id="region-test-start" type="button" class="challenge"><span class="challenge-icon" aria-hidden="true">🗾</span><span><b><ruby>日本列島<rt>にほんれっとう</rt></ruby>の<ruby>種類<rt>しゅるい</rt></ruby></b><small><ruby>地方<rt>ちほう</rt></ruby>をえらぶ・9<ruby>問<rt>もん</rt></ruby></small></span></button>
        <button id="emblem-test-start" type="button" class="challenge"><span class="challenge-icon" aria-hidden="true">🏅</span><span><b><ruby>県章<rt>けんしょう</rt></ruby><ruby>名人<rt>めいじん</rt></ruby></b><small>マークでえらぶ・5<ruby>問<rt>もん</rt></ruby></small></span></button>
        <button id="symbol-test-start" type="button" class="challenge"><span class="challenge-icon" aria-hidden="true">🗺️</span><span><b><ruby>地図<rt>ちず</rt></ruby><ruby>記号<rt>きごう</rt></ruby><ruby>名人<rt>めいじん</rt></ruby></b><small><ruby>一覧<rt>いちらん</rt></ruby>を<ruby>見<rt>み</rt></ruby>て5<ruby>問<rt>もん</rt></ruby></small></span></button>
      </div>
    </section>
    <div class="region-heading">
      <h2 id="region-heading" class="menu-title" tabindex="-1"><ruby>都道府県<rt>とどうふけん</rt></ruby>たんけん <small>1つの<ruby>都道府県<rt>とどうふけん</rt></ruby>・<ruby>地方<rt>ちほう</rt></ruby>ごとに <ruby>級<rt>きゅう</rt></ruby>をえらぶ</small></h2>
      <label id="age-label" for="age">ねんれい <select id="age"></select></label>
    </div>
    <p id="level-hint" class="level-hint" role="status" hidden></p>
    <button id="resume" class="secondary" hidden>つづきから</button>
    <div id="assigned-course" hidden></div>
    <div id="courses"></div>
    <div class="menu-extra">
      <span id="national-courses" class="national-courses"></span>
      <button id="export" class="secondary">UI・通信ログを保存</button>
    </div>
  </section>
  <section id="symbol-list" hidden>
    <h2 id="symbol-list-title" class="menu-title" tabindex="-1"><ruby>地図<rt>ちず</rt></ruby><ruby>記号<rt>きごう</rt></ruby>の<ruby>一覧<rt>いちらん</rt></ruby></h2>
    <p class="symbol-list-note"><ruby>記号<rt>きごう</rt></ruby>を<ruby>押<rt>お</rt></ruby>すと、<ruby>絵<rt>え</rt></ruby>と<ruby>説明<rt>せつめい</rt></ruby>が<ruby>出<rt>で</rt></ruby>るよ。</p>
    <div class="symbol-list-actions"><div class="symbol-level-starts"></div><button type="button" class="secondary symbol-list-back">トップへ<ruby>戻<rt>もど</rt></ruby>る</button></div>
    <div id="symbol-list-groups"></div>
    <div class="symbol-list-actions"><div class="symbol-level-starts"></div><button type="button" class="secondary symbol-list-back">トップへ<ruby>戻<rt>もど</rt></ruby>る</button></div>
  </section>
  <section id="region-test" hidden>
    <div class="progress"><strong id="region-test-title">日本列島の種類</strong><span id="region-test-count"></span></div>
    <div id="region-test-question">
      <h2 id="region-test-prompt" tabindex="-1"><ruby>色<rt>いろ</rt></ruby>がついたのは どの<ruby>地方<rt>ちほう</rt></ruby>？</h2>
      <div class="region-test-grid">
        <figure id="emblem-test-figure" hidden><img id="emblem-test-image" alt="都道府県のマーク"><div id="symbol-test-picture" hidden></div><span id="symbol-test-arrow" aria-hidden="true" hidden>➡</span><div id="symbol-test-image" role="img" aria-label="地図記号" hidden></div></figure>
        <div class="map-frame" id="region-test-map-frame">
          <svg id="region-test-map" viewBox="26 15 718 615" role="img" aria-label="色のついた範囲がある日本地図">
            <rect class="region-inset" x="510" y="416" width="230" height="150" rx="12"/>
            <text x="524" y="442">南の島々（拡大）</text>
            <g id="region-test-outlines"></g>
          </svg>
        </div>
        <div>
          <ul id="region-test-choices" role="list" aria-label="選択肢"></ul>
          <button id="emblem-test-hint" type="button" class="secondary" hidden>ヒント</button>
          <p id="emblem-test-hint-text" hidden></p>
          <p id="region-test-voice-answer" class="voice-answer" role="status" hidden></p>
          <div id="region-test-voice">
            <p id="region-test-format">選んだ地方の名前を言ってね。</p>
            <button id="region-test-voice-confirm" type="button" hidden>この答えで答える</button>
            <button id="region-test-mic" type="button" aria-describedby="region-test-format region-test-voice-status">🎙 声で答える</button>
            <p id="region-test-voice-status" role="status"></p>
          </div>
          <p id="region-test-feedback" role="status" hidden></p>
          <p id="emblem-test-meaning" hidden></p>
          <button id="region-test-next" type="button" hidden>つぎの問題</button>
        </div>
      </div>
    </div>
    <h2 id="region-test-score" tabindex="-1" hidden></h2>
    <p id="region-test-sync" role="status" hidden></p>
    <div class="region-test-actions">
      <button id="region-test-retry" type="button" hidden>もう一度</button>
      <button id="region-test-back" type="button" class="secondary">トップへ戻る</button>
    </div>
  </section>
  <section id="game" hidden>
    <div class="progress"><strong id="course"></strong><span id="count" aria-live="polite"></span></div>
    <div id="phase-map">
    <p class="instruction" id="prompt">ピースを 地図の ぴったりの場所へ <span id="board-label"></span></p>
    <div id="placement-recall" hidden>
      <h2 id="recall-prompt" tabindex="-1">ぴったり！ どの都道府県かな？</h2>
      <button type="button" id="reveal-prefecture">名前を たしかめる</button>
    </div>
    <div id="placement-map" class="play">
      <div id="placement-tray" class="tray">
        <button type="button" id="piece" aria-label="ピースをつかむ" aria-pressed="false">
          <svg id="pieceImage" viewBox="0 0 120 90" aria-hidden="true" focusable="false">
            <g id="pieceLayer">
              <path id="piecePath" fill="#f4a742" stroke="#703a14" stroke-width="2" vector-effect="non-scaling-stroke" fill-rule="evenodd"/>
            </g>
          </svg>
          <span>ピースを つかむ</span>
        </button>
        <div class="map-controls"><button id="zoom" class="secondary">ちいきを 拡大</button><button id="hint" class="secondary">ヒント</button></div>
      </div>
      <div class="map-frame">
        <svg id="map" viewBox="0 0 755 635" role="group" aria-label="日本地図。地図にピースをはめる。矢印キーで候補を移動し、Enterでおく。" tabindex="0">
          <g id="inset"><rect x="510" y="416" width="230" height="162" rx="12"/><text x="524" y="439">おきなわ（拡大）</text></g>
          <g id="outlines"></g>
          <path id="ghost" fill-rule="evenodd" pointer-events="none" visibility="hidden"/>
        </svg>
      </div>
    </div>
    <p id="feedback" role="status" aria-live="polite">ドラッグするか、ピースと置く場所を順にタップ。</p>
    </div>
    <div id="phase-explore" hidden>
      <h2 id="pref-name" tabindex="-1"></h2>
      <p id="pref-capital"></p>
      <div id="fact-map-panel" class="discovery-map">
        <svg id="fact-map" viewBox="0 0 560 330" role="group" aria-label="都道府県と周辺の地図。県庁、地形、産業・特産品のしるし。">
          <defs>
            <clipPath id="fact-clip"><use href="#fact-shape"/></clipPath>
          </defs>
          <g id="fact-neighbors" aria-hidden="true"></g>
          <path id="fact-shape" fill-rule="evenodd" clip-rule="evenodd"/>
          <g id="fact-land-clip" aria-hidden="true"><path id="fact-land-extent" hidden/></g>
          <g id="fact-neighbor-names" aria-hidden="true"></g>
          <g id="fact-water" aria-hidden="true"></g>

          <g id="fact-routes" aria-hidden="true"></g>
          <g id="fact-product-regions" clip-path="url(#fact-clip)" aria-hidden="true"></g>
          <g id="fact-rivers" clip-path="url(#fact-clip)"></g>
          <g id="fact-peaks"></g>
          <g id="fact-leaders" aria-hidden="true"></g>
          <g id="fact-terrain-labels" aria-hidden="true"></g>
          <g id="fact-pins"></g>
        </svg>
        <div id="map-industry-shortcuts" class="industry-shortcuts" role="group" aria-label="地図で見る産業・特産品を選ぶ" hidden></div>
      </div>
      <article id="explore-fact" class="fact" aria-live="polite">
        <h3 id="fact-title"></h3>
        <p id="fact-text"></p>
        <figure id="fact-photo" class="feature-photo" hidden><img id="fact-photo-img" alt="" loading="lazy"><figcaption><span id="fact-photo-caption"></span> <a id="fact-photo-credit" target="_blank" rel="noopener noreferrer"></a></figcaption></figure>
        <div id="land-stories" hidden></div>
        <div id="industry-stories" hidden></div>
      </article>
      <div class="map-key">
        <span id="capital-key-group" hidden>★ 県庁所在地</span>
        <span id="terrain-key-group" hidden>川・山と地形</span>
        <span id="industry-key-group" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><g id="industry-key-symbol" class="industry-icon"></g></svg><span id="industry-name"></span></span>
      </div>
      <figure id="pref-emblem" class="emblem-card" hidden><img id="pref-emblem-img" alt=""><figcaption><p id="pref-emblem-label"></p><p id="pref-emblem-meaning"></p><a id="pref-emblem-credit" target="_blank" rel="noopener noreferrer">Wikimedia Commons</a></figcaption></figure>
      <p class="map-note" id="map-caption"></p>
      <p id="nearby-prefectures" hidden><span id="land-neighbor-list"></span><span id="sea-neighbor-list"></span></p>
      <p id="relief-list-title" class="map-note" hidden>地形の一覧</p>
      <div id="relief-controls" role="group" hidden aria-labelledby="relief-list-title"></div>
      <div class="feature-keys" id="feature-keys">
        <button id="discover-capital" aria-pressed="false" class="secondary">★ 県庁 <span hidden>✓</span></button>
        <button id="discover-land" aria-pressed="false" class="secondary">● 地形 <span hidden>✓</span></button>
        <button id="discover-coast" aria-pressed="false" class="secondary" hidden>🏝 海・島 <span hidden>✓</span></button>
        <button id="discover-industry" aria-pressed="false" class="secondary">産業・特産品 <span hidden>✓</span></button>
        <button id="discover-factory" aria-pressed="false" class="secondary" hidden>🏭 工業 <span hidden>✓</span></button>
        <button id="discover-transport" aria-pressed="false" class="secondary" hidden>🚄 交通 <span hidden>✓</span></button>
        <button id="discover-nature" aria-pressed="false" class="secondary" hidden>🌲 国立公園 <span hidden>✓</span></button>
      </div>
      <p class="map-note" id="quiz-unlock-hint" role="status">「地形」と「産業・特産品」を ひらいてから クイズへ。</p>
      <button id="start-quiz" aria-describedby="quiz-unlock-hint" disabled>特徴クイズに すすむ</button>
    </div>
    <div id="phase-quiz" hidden>
      <p id="quiz-name"></p>
      <h2 id="quiz-prompt" tabindex="-1"></h2>
      <img id="quiz-image" alt="" hidden>
      <ul id="choices" aria-label="選択肢" role="list"></ul>
      <p id="quiz-voice-answer" class="voice-answer" role="status" hidden></p>
      <div id="quiz-voice">
        <p id="quiz-format"></p>
        <button id="quiz-voice-confirm" type="button" hidden>この答えで答える</button>
        <button id="quiz-mic" type="button" aria-describedby="quiz-format quiz-voice-status">🎙 声で答える</button>
        <p id="quiz-voice-status" role="status"></p>
      </div>
      <p id="quiz-feedback" role="status" hidden></p>
      <button id="next" hidden>つぎの問題</button>
    </div>
    <div class="actions">
      <button id="quit" class="secondary">トップへ戻る</button>
    </div>
  </section>
  <section id="result" hidden>
    <h2>都道府県 たんけん クリア！</h2>
    <p id="summary"></p><p id="result-sync" role="status"></p>
    <button id="again">トップへ戻る</button>
  </section>
</main>
<dialog id="medal-dialog" aria-labelledby="medal-title" aria-describedby="medal-status">
  <h2 id="medal-title">メダル</h2>
  <div id="medal-stamp" class="medal-stamp"><small id="medal-tier"></small><b>地</b><small>ち</small></div>
  <p id="medal-score"></p>
  <p id="medal-status" role="status"></p>
  <button id="medal-retry" class="secondary" hidden>もう一度 同期</button>
  <form method="dialog"><button type="submit">とじる</button></form>
</dialog>
<footer>
  地図の出典
  <a href="https://github.com/dataofjapan/land" target="_blank" rel="noopener">都道府県の輪郭</a>・
  <a href="https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-W05.html" target="_blank" rel="noopener">国土数値情報「河川」</a>・
  <a href="https://www.gsi.go.jp/kihonjohochousa/kihonjohochousa41139.html" target="_blank" rel="noopener">国土地理院「日本の主な山岳標高」</a>・
  <a href="https://geo.maderaojen.me/en/" target="_blank" rel="noopener">国土数値情報「行政区域」加工データ</a>。
  <details><summary>産業・特産品の参考資料</summary>
    <a href="https://www.yaruki-assist.com/tips/regular-exam/post-2/" target="_blank" rel="noopener noreferrer">やる気アシスト</a>・
    <a href="https://manchiri.com/chuugaku/hokkaido/" target="_blank" rel="noopener noreferrer">マンガでわかる中学地理</a>・
    <a href="https://note.com/eikouroom/n/ne2f853700528" target="_blank" rel="noopener noreferrer">永高の中学受験部屋</a>・
    <a href="https://testea.net/chugaku-juken/tirihoxtukaidou/" target="_blank" rel="noopener noreferrer">TESTEA</a>・
    <a href="https://www.maff.go.jp/j/kanbo/tiho/todouhuken_gaiyou2022.html" target="_blank" rel="noopener noreferrer">農林水産省の都道府県資料</a>・
    <a href="https://www.meti.go.jp/statistics/tyo/kkj/seizo_result.html" target="_blank" rel="noopener noreferrer">経済産業省の製造業統計</a>。
  </details>
  地形の着色は学習用の目安です。<a href="https://www.gsi.go.jp/bousaichiri/lc_index.html" target="_blank" rel="noopener noreferrer">国土地理院の土地条件図</a>。産地の資料は、<a href="https://www.maff.go.jp/j/kanbo/tiho/todouhuken_gaiyou2022.html" target="_blank" rel="noopener">農林水産省の都道府県資料</a>などを参照しています。
</footer>
<script>
"use strict";

const $ = id => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const PREFIX = "chokomana-geography-v1:";
const BOARD = "0 0 755 635";
const IDLE = 180000;
const time = () => new Date().toISOString();
const uuid = () => crypto.randomUUID();
const device = load("device") || [...crypto.getRandomValues(new Uint8Array(32))]
  .map(v => v.toString(16).padStart(2, "0")).join("");
let storageWorks = save("device", device), args, profile, owner = "local";
let pending, hello = "waiting", attempt, stage = "menu", armed, drag, options;
let zoomed = false, keyboard = -1, activeSince, lastActivity, idleTimer, paths = new Map(), prefectures, menus;
let cache, medalResult, planLaunchHandled = false;
let autoVoice = true;
const savedVoiceVolume = load("voice-volume");
let voiceVolume = Number.isInteger(savedVoiceVolume) && savedVoiceVolume >= 0 && savedVoiceVolume <= 100
  ? savedVoiceVolume : 100;
let quizListener, pendingSpokenChoice, regionTest;
// 読み上げの速さ（5段階、並びは集約アプリと同じ）。「普通」を前より少し速くしている（前は0.96）。
const VOICE_SPEEDS = [["速い", 1.35], ["やや速い", 1.22], ["普通", 1.1], ["やや遅い", .98], ["遅い", .86]];
const savedVoiceSpeed = load("voice-speed");
const hasSavedVoiceSpeed = Number.isInteger(savedVoiceSpeed) && Boolean(VOICE_SPEEDS[savedVoiceSpeed]);
let voiceSpeed = hasSavedVoiceSpeed ? savedVoiceSpeed : 2;
// この端末で速さを選んでいないときは、集約アプリで選んだ速さを使う。
function applyHubVoiceSpeed() {
  const raw = args?.hub_speech_speed;
  const hub = raw === null || raw === undefined || raw === "" ? NaN : Number(raw);
  if (hasSavedVoiceSpeed || !Number.isInteger(hub) || !VOICE_SPEEDS[hub] || hub === voiceSpeed) return;
  voiceSpeed = hub;
  if ($("voice-speed").options.length) $("voice-speed").value = String(voiceSpeed);
}
let speechLockTimer = null;
const QuizRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

function load(key) {
  try { return JSON.parse(localStorage.getItem(PREFIX + key)); }
  catch { return null; }
}
function save(key, value) {
  try { localStorage.setItem(PREFIX + key, JSON.stringify(value)); return true; }
  catch { return false; }
}
function persist() {
  if (!args || !cache) return;
  cache.active = attempt || null;
  storageWorks = save(owner, cache);
  updateConnection();
}
function post(type, values = {}) {
  parent.postMessage({isStreamlitMessage:true, type:"streamlit:" + type, ...values}, "*");
}
function send(action, extra = {}) {
  if (pending) return;
  const id = uuid();
  pending = {id, action, started:performance.now(), timer: setTimeout(() => {
    pending = null;
    hello = "retry";
    diagnostic("request",{operation:action,outcome:"timeout",ms:26000});
    if (action === "sync" && medalResult?.mode==="saving") setMedalMode("retry");
    if (action === "hello" && !cache) selectOwner("local");
    updateConnection();
  }, 26000)};
  post("setComponentValue", {value:{id, action, device, ...extra}, dataType:"json"});
}
function updateConnection() {
  const waiting = cache?.queue.length || 0;
  const label = profile ? (hello === "relink" ? "ホームから開き直して学習記録を同期してください。"
    : hello === "invalid" ? "保存できない記録があります。ログを端末に保存できます。"
    : waiting ? (hello === "retry" ? `同期できませんでした。再同期できます（${waiting}件）。` : `同期待ち ${waiting}件`) : "ちょこまなと連携中")
    : ({waiting:"学習記録を準備中…", invalid_ticket:"起動リンクを確認できません。ホームから開き直してください。",
        retry:"通信を確認できません。端末内で学習できます。", local:"この端末に学習記録を保存します。"}[hello] || "");
  $("connection").textContent = label + (cache?.rejected && hello !== "invalid" ? " 未同期の記録あり。" : "") + (storageWorks ? "" : " ブラウザを閉じると未同期の記録は消えます。");
  $("retry").hidden = !["retry", "invalid_ticket"].includes(hello) && !waiting;
  $("retry").disabled = !!pending;
}
function sync() {
  if (profile && cache.queue.length && !pending) {
    send("sync", {profile, attempt:cache.queue[0]});
    updateConnection();
  }
}
// 学習の記録を、ちりのサーバー（Streamlit）を通さずにSupabaseのEdge Functionへ直接送る。
// 終わってすぐ本体へ戻っても、ちりのサーバーとの通信が止まっても、本体の「今日やること」に反映させるため。
// 1件ずつ独立に送るので、前の記録が送れなくても後ろの記録は止まらない。
// 同じ記録が両方の経路で届いても、DB側は同じ回を二重に保存しない。
let directBusy = false, directAgain = false;
const directSkip = new Set();
async function directFlush(reason) {
  if (!profile || !cache || !args?.commit_url || !cache.queue.length) return;
  if (directBusy) { directAgain = true; return; }
  directBusy = true;
  try {
    for (const item of [...cache.queue]) {
      if (directSkip.has(item.id)) continue;
      const body = JSON.stringify({device, profile, attempt:item});
      const started = performance.now();
      let status = 0, result = null;
      try {
        const r = await fetch(args.commit_url, {method:"POST", headers:{"content-type":"application/json"},
          body, keepalive:body.length < 60000, credentials:"omit"});
        status = r.status;
        result = await r.json().catch(() => null);
      } catch (error) {
        diagnostic("direct_save", {reason, outcome:"network", error:String(error?.name || "error").slice(0,40)});
        break;
      }
      diagnostic("direct_save", {reason, outcome:result?.ok ? "saved" : "failed", code:status,
        error:result?.ok ? null : String(result?.error || "").slice(0,40), ms:Math.round(performance.now()-started)});
      if (result?.ok && result.attempt_id === item.id) {
        cache.queue = cache.queue.filter(other => other.id !== item.id);
        if (medalResult?.id === item.id && result.medal_saved) setMedalMode("saved");
        if (hello === "retry" || hello === "invalid") hello = "linked";
        persist();
      } else if (status === 422 || status === 400) {
        // 古い版の記録など、この経路で扱えない記録は、いつものサーバー経由に任せる。
        directSkip.add(item.id);
      } else if (status === 403) break;
    }
  } finally {
    directBusy = false;
    updateConnection();
    if (directAgain) { directAgain = false; setTimeout(() => directFlush(reason + "_again"), 300); }
  }
}
document.addEventListener("visibilitychange", () => { if (document.hidden) directFlush("hidden"); });
window.addEventListener("pagehide", () => directFlush("pagehide"));
// 送れていない記録が残っていれば、学習の邪魔をしないように裏でときどき送り直す。
setInterval(() => { if (cache?.queue.some(item => !directSkip.has(item.id))) directFlush("interval"); }, 15000);
function selectOwner(next) {
  if (cache && next === owner) return;
  if (cache) { stopTime(); persist(); }
  owner = next;
  cache = load(owner) || {queue:[], history:[], active:null};
  attempt = cache.active;
  zoomed = false;
  if (attempt && (!menuForVersion(attempt.menu, attempt.content_version)?.prefectures.includes(attempt.pref)
      || !["map","explore","quiz"].includes(attempt.phase))) {
    cache.previous_active = attempt;
    attempt = null;
    persist();
  }
  showMenu();
}
let lastGoTop = null;
function receive(event) {
  if (event.source !== parent || event.data?.type !== "streamlit:render") return;
  const oldGraduation = JSON.stringify([args?.graduated_units || [], args?.unlocked_units || []]);
  args = event.data.args;
  applyHubVoiceSpeed();
  const goTop = args.go_top || 0;
  if (lastGoTop === null) lastGoTop = goTop;
  else if (goTop !== lastGoTop) {
    lastGoTop = goTop;
    if (prefectures && stage !== "menu") {
      stopTime();
      regionTest = null;
      persist();
      showMenu();
      $("region-heading")?.focus({preventScroll:true});
    }
  }
  if (!prefectures) init();
  else if (stage === "menu" && oldGraduation !== JSON.stringify([args.graduated_units || [], args.unlocked_units || []])) showMenu();
  const ack = args.ack;
  if (ack && ack.id === pending?.id) {
    const action = pending.action;
    diagnostic("request",{operation:action,outcome:ack.status,stage:ack.stage || action,code:ack.http_status || null,
      db_code:ack.db_code, failure:ack.failure, column:ack.column, constraint:ack.constraint,
      ms:Math.round(performance.now()-pending.started)});
    clearTimeout(pending.timer);
    pending = null;
    hello = ack.status;
    if (action === "hello") {
      profile = args.profile || null;
      selectOwner(profile || "local");
      if (ack.status !== "linked" || !startAssignedCourse()) {
        if (stage === "menu") showMenu();
      }
      if (profile) { sync(); directFlush("hello"); }
    } else if (ack.status === "saved") {
      cache.queue = cache.queue.filter(item => item.id !== ack.attempt_id);
      if (medalResult?.id===ack.attempt_id && ack.medal_saved) setMedalMode("saved");
      persist();
      sync();
    } else if (medalResult?.mode==="saving") {
      setMedalMode(ack.status==="relink" ? "relink" : ack.status==="invalid" ? "invalid" : "retry");
    }
  }
  updateConnection();
}
function shuffled(values) {
  values = [...values];
  for (let i = values.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [values[i], values[j]] = [values[j], values[i]];
  }
  return values;
}
function init() {
  prefectures = new Map(args.map.map(p => [p.id, p]));
  menus = new Map(args.menus.map(menu => [menu.menu_id, menu]));
  for (const pref of prefectures.values()) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", pref.path);
    path.setAttribute("fill-rule", "evenodd");
    path.dataset.id = pref.id;
    $("outlines").append(path);
    paths.set(pref.id, path);
  }
  const ages = Array.from({length:11}, (_,i)=> {
    const choice = document.createElement("option");
    choice.value = String(i+1);
    choice.textContent = i === 10 ? "11さい いじょう" : `${i+1}さい`;
    return choice;
  });
  $("age").replaceChildren(...ages);
  updateVoiceControl();
  diagnostic("ui_ready",{build:args.build,touch:navigator.maxTouchPoints>0,screen_width:window.innerWidth});
  if (args.catalog_status) diagnostic("request",args.catalog_status);
  if (args.configured) send("hello");
  else {
    hello = "local";
    selectOwner("local");
  }
}
function display(next) {
  if (stage !== next) {
    stopQuizListening();
    if (stage === "game" || stage === "region-test") clearSpokenChoice();
    if (next === "menu") cancelSpeech();
    diagnostic("screen",{view:next});
  }
  stage = next;
  for (const name of ["menu", "symbol-list", "region-test", "game", "result"]) $(name).hidden = name !== next;
}
function ageValue() {
  return Number(args.age || cache.age || 6);
}
const AREA_LABELS = {
  hokkaido:"北海道", tohoku:"東北", kanto:"関東", chubu:"中部", kinki:"近畿",
  chugoku:"中国", shikoku:"四国", kyushu:"九州", okinawa:"沖縄",
};
const REGION_TEST_READINGS = {
  hokkaido:"ほっかいどう", tohoku:"とうほく", kanto:"かんとう", chubu:"ちゅうぶ",
  kinki:"きんき", chugoku:"ちゅうごく", shikoku:"しこく", kyushu:"きゅうしゅう", okinawa:"おきなわ",
};
const REGION_TEST_PROMPT = "色がついたのは、どの地方？";
const EMBLEM_TEST_PROMPT = "このマークは、どこの都道府県のマーク？";
let regionPromptHtml = null;
function emblemTest() { return regionTest?.kind === "emblems"; }
// 地図記号名人（kind="symbols"）。今の段階（step）の記号が全部正解になると、次の段階の記号も出る。
const SYMBOL_TEST_PROMPT = "この{地図|ちず}{記号|きごう}は、{何|なに}を{表|あらわ}す？";
function symbolTest() { return regionTest?.kind === "symbols"; }
function markPlain(text) { return String(text).replace(/\{([^|{}]+)\|[^{}]+\}/g, "$1"); }
function markRuby(text) { return String(text).replace(/\{([^|{}]+)\|([^{}]+)\}/g, "<ruby>$1<rt>$2</rt></ruby>"); }
// 級（step 1＝初級、2＝中級、3＝上級）。出題は、その級までの記号。
// 中級は初級の記号、上級は初級・中級の記号が全部（最後の答えで）正解になると開く。
function symbolLevel() { return regionTest?.symbolLevel || 1; }
function symbolPool(level = symbolLevel()) {
  return Object.keys(args.symbols).filter(key => args.symbols[key].step <= level);
}
function symbolLevelOpen(level) {
  // 「きょうやること」で出た級、みまもりで1つ下の級を修了・この級の鍵を解除した級も開いている。
  if (level <= 1 || symbolAssignedLevel() === level) return true;
  if (cmCourseIsGraduated({menu_id:symbolMenu(level - 1)}) || (args.unlocked_units || []).includes(symbolMenu(level))) return true;
  const results = load("symbol-results") || {};
  return Object.keys(args.symbols).every(key => args.symbols[key].step >= level || results[key]?.last === true);
}
// 「きょうやること」から地図記号名人の級が出ているときの級（なければ 0）。
function symbolAssignedLevel() {
  const assignment = args.assignment;
  if (!assignment?.plan_item_id || assignment.content_version !== args.symbol_test_version) return 0;
  const found = Object.entries(args.symbol_test_menus).find(([, menu]) => menu === assignment.menu_id);
  return found ? Number(found[0]) : 0;
}
function symbolMenu(level = symbolLevel()) { return args.symbol_test_menus[String(level)]; }
function renderSymbolStarts() {
  for (const box of document.querySelectorAll(".symbol-level-starts")) {
    box.replaceChildren(...[1, 2, 3, 4].map(level => {
      const open = symbolLevelOpen(level), button = document.createElement("button");
      button.type = "button";
      if (level > 1) button.className = "secondary";
      button.innerHTML = (open ? "" : "🔒 ") + args.symbol_level_labels[level] + "（" + symbolPool(level).length + "{個|こ}）・5{問|もん}にチャレンジ".replace(/\{([^|{}]+)\|([^{}]+)\}/g, "<ruby>$1<rt>$2</rt></ruby>");
      button.disabled = !open;
      // まず、その級の出題範囲の一覧を見せる。チャレンジはそこから始める。
      button.onclick = () => { cancelSpeech(); showSymbolList(level); };
      return button;
    }));
  }
}
function renderSymbolRangeStart(level) {
  for (const box of document.querySelectorAll(".symbol-level-starts")) {
    const start = document.createElement("button"), back = document.createElement("button");
    start.type = back.type = "button";
    start.innerHTML = markRuby("この{記号|きごう}から5{問|もん}にチャレンジ");
    start.onclick = () => {
      cancelSpeech();
      beginRegionTest("symbols", level);
      $("region-test").scrollIntoView({block:"start"});
    };
    back.className = "secondary";
    back.innerHTML = markRuby("{地図|ちず}{記号|きごう}の{一覧|いちらん}に{戻|もど}る");
    back.onclick = () => { cancelSpeech(); showSymbolList(); };
    box.replaceChildren(start, back);
  }
}
// 地図記号の一覧。チャレンジの前に見て、押した記号の絵と説明を読み上げる。
let symbolListKey = null;
function readSymbolListItem() {
  if (stage !== "symbol-list" || !symbolListKey) return;
  const extra = args.symbol_extras[symbolListKey], item = extra || args.symbols[symbolListKey];
  speakText((extra ? item.reading : markPlain(item.name).replace(/（.*/u, "")) + "。" + markPlain(item.origin));
}
function toggleSymbolDetail(key, button) {
  cancelSpeech();
  document.querySelector(".symbol-detail")?.remove();
  for (const other of $("symbol-list-groups").querySelectorAll("button")) other.setAttribute("aria-expanded", "false");
  symbolListKey = symbolListKey === key ? null : key;
  if (!symbolListKey) return;
  const detail = document.createElement("div");
  detail.className = "symbol-detail";
  const item = args.symbols[key] || args.symbol_extras[key];
  detail.innerHTML = (item.picture || item.svg) + "<p>" + markRuby(item.origin) + "</p>";
  button.setAttribute("aria-expanded", "true");
  button.after(detail);
  readSymbolListItem();
}
// range を渡すと、その級の出題範囲（初級＝初級、中級＝初級＋中級、上級＝全部）だけを見せる。
let symbolListTitle = null;
function showSymbolList(range = null) {
  symbolListKey = null;
  if (symbolListTitle === null) symbolListTitle = $("symbol-list-title").innerHTML;
  $("symbol-list-title").innerHTML = range ? markRuby(args.symbol_level_labels[range] + "の{出題|しゅつだい}{範囲|はんい}（" +
    symbolPool(range).length + "{個|こ}）") : symbolListTitle;
  const grid = entries => {
    const box = document.createElement("div");
    box.className = "symbol-grid";
    box.append(...entries.map(([key, item]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("aria-expanded", "false");
      button.innerHTML = item.svg + "<span>" + markRuby(item.name) + "</span>";
      button.onclick = () => toggleSymbolDetail(key, button);
      return button;
    }));
    return box;
  };
  const lockNotes = {2:"{初級|しょきゅう}の{記号|きごう}が{全部|ぜんぶ}できたら、{中級|ちゅうきゅう}のチャレンジが{開|ひら}くよ",
    3:"{中級|ちゅうきゅう}までの{記号|きごう}が{全部|ぜんぶ}できたら、{上級|じょうきゅう}のチャレンジが{開|ひら}くよ",
    4:"{上級|じょうきゅう}までの{記号|きごう}が{全部|ぜんぶ}できたら、{名人|めいじん}のチャレンジが{開|ひら}くよ"};
  const steps = [1, 2, 3, 4].filter(level => !range || level <= range).flatMap(level => {
    const entries = Object.entries(args.symbols).filter(([, item]) => item.step === level);
    const heading = document.createElement("h3");
    heading.innerHTML = markRuby(args.symbol_level_labels[level]) + `（${entries.length}）` +
      (range || symbolLevelOpen(level) ? "" : "<small>🔒 " + markRuby(lockNotes[level]) + "</small>");
    if (level < 4) return [heading, grid(entries)];
    // 名人の記号は数が多いので、なかまの名前を押すと開く。
    return [heading, ...args.symbol_groups.map(([group, title]) => {
      const members = entries.filter(([, item]) => item.group === group);
      const box = document.createElement("details"), label = document.createElement("summary");
      label.innerHTML = markRuby(title) + `（${members.length}）`;
      box.append(label, grid(members));
      return box;
    }).filter(box => box.querySelector("button"))];
  });
  $("symbol-list-groups").replaceChildren(...steps);
  if (range) renderSymbolRangeStart(range); else renderSymbolStarts();
  display("symbol-list");
  $("symbol-list-title").focus({preventScroll:true});
  $("symbol-list").scrollIntoView({block:"start"});
}
function showSymbolPicture(key) {
  // 線でかく記号には絵がない。
  if (!args.symbols[key].picture) return;
  $("symbol-test-picture").innerHTML = args.symbols[key].picture + markRuby("{絵|え}で{見|み}ると");
  $("symbol-test-picture").hidden = $("symbol-test-arrow").hidden = false;
}
// 県章名人のヒント: 意味の説明から、答えの都道府県名を伏せる。
function emblemHint(pid) {
  const pref = args.discovery[pid];
  const names = [pref.name, pref.name.length > 2 ? pref.name.slice(0, -1) : null].filter(Boolean);
  return names.reduce((text, name) => text.replaceAll(name, "〇〇"), pref.emblem.meaning);
}

// 日本列島の種類（kind="regions"）と県章名人（kind="emblems"）は同じ画面と音声回答を使う。
function beginRegionTest(kind = "regions", level = 1) {
  const emblems = kind === "emblems", symbols = kind === "symbols";
  const areas = availableCourses().flatMap(courseAreas);
  const outlines = $("region-test-outlines");
  if (!outlines.childElementCount) {
    outlines.replaceChildren(...[...prefectures.values()].map(pref =>
      svgNode("path", {d:pref.path, "fill-rule":"evenodd", "data-prefecture":pref.id})));
  }
  if (regionPromptHtml === null) regionPromptHtml = $("region-test-prompt").innerHTML;
  const order = emblems
    ? cmPriorityFirst(shuffled(Object.keys(args.discovery).filter(id => args.discovery[id].emblem)), load("emblem-results") || {})
        .slice(0, args.emblem_test_count).map(key => ({key}))
    : symbols ? cmPriorityFirst(shuffled(symbolPool(level)), load("symbol-results") || {}).slice(0, args.symbol_test_count).map(key => ({key}))
    : shuffled(areas);
  regionTest = {id:uuid(), kind, started:time(), questions:[], intervals:[],
    order, index:0, correct:0, answer:null,
    ...(symbols ? {symbolLevel:level, assignment:symbolAssignedLevel() === level ? args.assignment.plan_item_id : null} : {})};
  medalResult = null;
  $("region-test-title").textContent = symbols ? "地図記号名人（" + args.symbol_level_labels[level] + "）" : emblems ? "県章名人" : "日本列島の種類";
  $("region-test-map-frame").hidden = emblems || symbols;
  $("emblem-test-figure").hidden = !emblems && !symbols;
  $("emblem-test-figure").classList.toggle("symbols", symbols);
  $("emblem-test-image").hidden = symbols;
  $("symbol-test-image").hidden = !symbols;
  $("symbol-test-picture").hidden = $("symbol-test-arrow").hidden = true;
  for (const id of ["emblem-test-hint-text","emblem-test-meaning","region-test-feedback"]) $(id).classList.toggle("symbols-text", symbols);
  $("region-test-format").textContent = symbols ? "選んだ名前を言ってね。" : emblems ? "選んだ都道府県の名前を言ってね。" : "選んだ地方の名前を言ってね。";
  $("region-test-question").hidden = false;
  $("region-test-score").hidden = true;
  $("region-test-sync").hidden = true;
  $("region-test-retry").hidden = true;
  display("region-test");
  drawRegionTestQuestion();
}
function drawRegionTestQuestion() {
  const target = regionTest.order[regionTest.index];
  $("emblem-test-hint").hidden = !emblemTest() && !symbolTest();
  $("emblem-test-hint-text").hidden = true;
  $("emblem-test-meaning").hidden = true;
  if (emblemTest()) {
    drawEmblemTestQuestion(target.key);
    return;
  }
  if (symbolTest()) {
    drawSymbolTestQuestion(target.key);
    return;
  }
  $("region-test-prompt").innerHTML = regionPromptHtml;
  regionTest.questions.push({target:target.key, shown:time()});
  wake();
  const highlighted = new Set(target.ids);
  for (const path of $("region-test-outlines").children) {
    path.classList.toggle("region-target", highlighted.has(path.dataset.prefecture));
  }
  // Every region can be selected each time. Use the same order as the course menu.
  $("region-test-choices").replaceChildren(...Object.entries(AREA_LABELS).map(([key,label]) => {
    const choice = document.createElement("li"), ruby = document.createElement("ruby"), reading = document.createElement("rt");
    choice.dataset.region = key;
    choice.dataset.answerKey = key;
    reading.textContent = REGION_TEST_READINGS[key];
    ruby.append(label, reading);
    choice.append(ruby);
    return choice;
  }));
  $("region-test-voice").hidden = false;
  clearSpokenChoice();
  updateQuizMic(QuizRecognition ? "" : "このブラウザーでは音声認識を使えません。音声認識に対応したブラウザーで開いてね。");
  $("region-test-count").textContent = `${regionTest.index + 1} / ${regionTest.order.length}`;
  $("region-test-feedback").hidden = true;
  $("region-test-next").hidden = true;
  $("region-test-prompt").focus({preventScroll:true});
  readCurrent();
}
function drawEmblemTestQuestion(pid) {
  const pref = args.discovery[pid];
  const choices = shuffled([pid, ...shuffled(pref.emblem.near).slice(0, 2)]);
  regionTest.questions.push({target:pid, choices, shown:time(), hint:false});
  wake();
  $("region-test-prompt").textContent = EMBLEM_TEST_PROMPT;
  $("emblem-test-image").src = pref.emblem.src;
  $("region-test-choices").replaceChildren(...choices.map(id => {
    const item = args.discovery[id];
    const choice = document.createElement("li"), ruby = document.createElement("ruby"), reading = document.createElement("rt");
    choice.dataset.region = id;
    choice.dataset.answerKey = id;
    reading.textContent = item.reading;
    ruby.append(item.name, reading);
    choice.append(ruby);
    return choice;
  }));
  $("region-test-voice").hidden = false;
  clearSpokenChoice();
  updateQuizMic(QuizRecognition ? "" : "このブラウザーでは音声認識を使えません。音声認識に対応したブラウザーで開いてね。");
  $("region-test-count").textContent = `${regionTest.index + 1} / ${regionTest.order.length}`;
  $("region-test-feedback").hidden = true;
  $("region-test-next").hidden = true;
  $("region-test-prompt").focus({preventScroll:true});
  readCurrent();
}
function drawSymbolTestQuestion(key) {
  // まちがいの選択肢は、似ている記号から1つ、出題中のほかの記号から1つ。
  const others = shuffled(symbolPool().filter(id => id !== key));
  const near = others.find(id => args.symbols[key].near.includes(id)) || others[0];
  const choices = shuffled([key, near, others.find(id => id !== near)]);
  regionTest.questions.push({target:key, choices, shown:time(), hint:false});
  wake();
  $("region-test-prompt").innerHTML = markRuby(SYMBOL_TEST_PROMPT);
  $("symbol-test-picture").hidden = $("symbol-test-arrow").hidden = true;
  $("symbol-test-image").innerHTML = args.symbols[key].svg;
  $("region-test-choices").replaceChildren(...choices.map(id => {
    const choice = document.createElement("li"), label = document.createElement("span");
    choice.dataset.region = id;
    choice.dataset.answerKey = id;
    label.innerHTML = markRuby(args.symbols[id].name);
    choice.append(label);
    return choice;
  }));
  $("region-test-voice").hidden = false;
  clearSpokenChoice();
  updateQuizMic(QuizRecognition ? "" : "このブラウザーでは音声認識を使えません。音声認識に対応したブラウザーで開いてね。");
  $("region-test-count").textContent = `${regionTest.index + 1} / ${regionTest.order.length}`;
  $("region-test-feedback").hidden = true;
  $("region-test-next").hidden = true;
  $("region-test-prompt").focus({preventScroll:true});
  readCurrent();
}
function showEmblemHint() {
  if (stage === "region-test" && symbolTest() && regionTest.answer === null) {
    const key = regionTest.order[regionTest.index].key, hint = "ヒント：" + args.symbols[key].hint;
    regionTest.questions.at(-1).hint = true;
    wake();
    showSymbolPicture(key);
    $("emblem-test-hint-text").innerHTML = markRuby(hint);
    $("emblem-test-hint-text").hidden = false;
    $("emblem-test-hint").hidden = true;
    speakText(markPlain(hint));
    return;
  }
  if (stage !== "region-test" || !emblemTest() || regionTest.answer !== null) return;
  const target = regionTest.order[regionTest.index].key;
  regionTest.questions.at(-1).hint = true;
  wake();
  const text = $("emblem-test-hint-text");
  text.textContent = "ヒント：" + emblemHint(target);
  text.hidden = false;
  $("emblem-test-hint").hidden = true;
  speakText(spokenReadings(text.textContent));
}
function answerRegionTest(key, method = "speech") {
  if (stage !== "region-test" || regionTest.answer !== null) return;
  const target = regionTest.order[regionTest.index].key;
  regionTest.answer = key;
  Object.assign(regionTest.questions.at(-1), {choice:key, answered:time(), input_method:method === "choice" ? "choice" : "speech"});
  if (regionTest.index + 1 === regionTest.order.length) stopTime();
  else wake();
  const correct = key === target;
  if (correct) regionTest.correct++;
  if (emblemTest()) cmRecordResult("emblem-results", target, correct);
  if (symbolTest()) cmRecordResult("symbol-results", target, correct);
  for (const choice of $("region-test-choices").children) {
    if (choice.dataset.region === target) choice.classList.add("region-correct");
    else if (choice.dataset.region === key) choice.classList.add("region-incorrect");
  }
  $("region-test-voice").hidden = true;
  const feedback = $("region-test-feedback");
  if (emblemTest()) {
    const pref = args.discovery[target];
    feedback.textContent = `${correct ? "せいかい！" : "こたえは"} ${pref.name}（${pref.reading}）`;
    $("emblem-test-hint").hidden = true;
    $("emblem-test-hint-text").hidden = true;
    $("emblem-test-meaning").textContent = `${pref.name}の${pref.emblem.label}：${pref.emblem.meaning}`;
    $("emblem-test-meaning").hidden = false;
  } else if (symbolTest()) {
    feedback.innerHTML = markRuby(`${correct ? "せいかい！" : "{答|こた}えは"} ${args.symbols[target].name}`);
    $("emblem-test-hint").hidden = true;
    $("emblem-test-hint-text").hidden = true;
    showSymbolPicture(target);
    $("emblem-test-meaning").innerHTML = markRuby(args.symbols[target].origin);
    $("emblem-test-meaning").hidden = false;
  } else {
    feedback.textContent = `${correct ? "せいかい！" : "こたえは"} ${AREA_LABELS[target]}（${REGION_TEST_READINGS[target]}）`;
  }
  feedback.hidden = false;
  const next = $("region-test-next");
  next.textContent = regionTest.index + 1 === regionTest.order.length ? "けっかを 見る" : "つぎの問題";
  next.hidden = false;
  next.focus({preventScroll:true});
  readCurrent();
}
function nextRegionTestQuestion() {
  if (stage !== "region-test" || regionTest.answer === null || $("region-test-next").hidden) return;
  regionTest.index++;
  if (regionTest.index < regionTest.order.length) {
    regionTest.answer = null;
    drawRegionTestQuestion();
    return;
  }
  $("region-test-question").hidden = true;
  $("region-test-count").textContent = "";
  $("region-test-next").hidden = true;
  $("region-test-retry").hidden = false;
  const score = $("region-test-score");
  score.textContent = `${regionTest.order.length}問中 ${regionTest.correct}問 せいかい！`;
  score.hidden = false;
  score.focus({preventScroll:true});
  const {id, started, questions, intervals, correct} = regionTest;
  const grade = ["gold","silver","bronze"][questions.length-correct] || "white";
  const emblems = emblemTest(), symbols = symbolTest();
  const record = {id, started, questions, intervals, ended:time(), status:"completed",
    menu:symbols ? symbolMenu() : emblems ? args.emblem_test_menu : args.region_test_menu,
    content_version:symbols ? args.symbol_test_version : emblems ? args.emblem_test_version : args.region_test_version,
    ...(symbols && regionTest.assignment ? {assignment:regionTest.assignment} : {})};
  cache.history.push(record);
  if (profile) cache.queue.push(record);
  medalResult = {id,grade,mode:profile ? "saving" : "local",regionTest:true,emblems,symbols};
  $("emblem-test-meaning").hidden = true;
  $("medal-score").textContent = (symbols ? "地図記号名人（" + args.symbol_level_labels[symbolLevel()] + "）　" : emblems ? "県章名人　" : "日本列島の種類　") + score.textContent;
  $("region-test-sync").hidden = false;
  persist();
  sync();
  directFlush("finish");
  updateMedal();
  $("medal-dialog").showModal();
  readCurrent();
}
function courseAreas(menu) {
  if (menu.region === "north") return [
    {key:"hokkaido", ids:["01"]}, {key:"tohoku", ids:menu.prefectures.filter(id=>id !== "01")},
  ];
  if (menu.region === "kyushu") return [
    {key:"kyushu", ids:menu.prefectures.filter(id=>id !== "47")}, {key:"okinawa", ids:["47"]},
  ];
  return menu.region === "all" ? [] : [{key:menu.region, ids:menu.prefectures}];
}
// 級。中級は、同じ地方の初級を修了するか、その地方の県をすべて初級で探検すると開く。
function menuLevel(menu) { return menu?.level || 1; }
function selectedLevel() {
  const level = Number(load("level")) || 1;
  return args.levels.some(item => item.level === level) ? level : 1;
}
function levelInfo(level) { return args.levels.find(item => item.level === level) || args.levels[0]; }
function previousLevelMenu(menu) {
  return args.menus.find(item => item.region === menu.region && menuLevel(item) === menuLevel(menu) - 1);
}
function cmCourseIsUnlocked(menu) { return (args.unlocked_units || []).includes(menu?.menu_id); }
function levelUnlocked(menu) {
  if (menuLevel(menu) <= 1 || cmCourseIsUnlocked(menu)) return true;
  const previous = previousLevelMenu(menu);
  if (!previous) return false;
  const completed = completedPrefectures(previous.region !== "all", menuLevel(previous));
  return cmCourseIsGraduated(previous) || previous.prefectures.every(id => completed.has(id));
}
function availableCourses(level = selectedLevel()) {
  const age = ageValue();
  return args.menus.filter(menu => menu.age_min <= age && age <= menu.age_max && menuLevel(menu) === level);
}
function completedPrefectures(regionalOnly, level = selectedLevel()) {
  return new Set(cache.history.filter(item => {
    if (item.status !== "completed" || !item.pref) return false;
    const menu = menus.get(item.menu);
    // Records of earlier versions share the 初級 menu ids.
    if (menuLevel(menu) !== level) return false;
    if (!regionalOnly) return true;
    return menu && menu.region !== "all" && menu.prefectures.includes(item.pref);
  }).map(item => item.pref));
}
function nationalCourseUnlocked(level = selectedLevel()) {
  const regional = availableCourses(level).filter(menu => menu.region !== "all");
  const completed = completedPrefectures(true, level);
  return regional.length > 0 && regional.every(menu =>
    cmCourseIsGraduated(menu) || menu.prefectures.every(id => completed.has(id)));
}
function canOpenCourse(menu) {
  if (cmCourseIsUnlocked(menu)) return true;
  return Boolean(menu && levelUnlocked(menu) && (menu.region !== "all" || nationalCourseUnlocked(menuLevel(menu))));
}
function beginCourse(menu, area, assignment = null, contentVersion = args.version) {
  if (!canOpenCourse(menu) || cmCourseIsGraduated(menu)) return;
  if (attempt) finish("abandoned");
  const ids = area?.ids || menu.prefectures;
  const learned = completedPrefectures(menu.region !== "all", menuLevel(menu));
  const fresh = ids.filter(id => !learned.has(id));
  attempt = {id:uuid(), menu:menu.menu_id, pref:shuffled(fresh.length ? fresh : ids)[0], started:time(),
    content_version:contentVersion,
    area:area?.key || null, mapZoomed:menu.region !== "all", phase:"map",
    actions:[], intervals:[], questions:[], assignment};
  medalResult = null;
  showQuestion();
  readCurrent();
}
function cmGraduationBadge(){
  const badge=document.createElement('span');
  badge.className='cm-graduation-badge';
  badge.setAttribute('aria-label','修了');
  badge.textContent='🌸 修了';
  return badge;
}
function cmCourseIsGraduated(menu){return (args.graduated_units||[]).includes(menu?.menu_id)}
function cmCourseButton(menu,label,sublabel,run){
  const button=courseButton(label,sublabel,run);
  if(cmCourseIsGraduated(menu)){
    button.disabled=true;
    button.classList.add('cm-graduation-complete');
    button.append(cmGraduationBadge());
  }
  return button;
}

function courseButton(label, sublabel, run) {
  const button = document.createElement("button");
  button.textContent = label;
  const count = document.createElement("small");
  count.textContent = sublabel;
  button.append(count);
  button.onclick = run;
  return button;
}
function menuForVersion(id, version) {
  if (version === args.version) return menus.get(id);
  if (version === args.quiz4_version) return args.quiz4_menus.find(menu => menu.menu_id === id);
  if (version === args.previous_version) return args.previous_menus.find(menu => menu.menu_id === id);
  if (version === args.legacy_version) return args.legacy_menus.find(menu => menu.menu_id === id);
  return null;
}
function assignedCourse() {
  const assignment = args.assignment;
  if (!assignment?.plan_item_id) return null;
  const menu = menuForVersion(assignment.menu_id, assignment.content_version);
  return menu?.prefectures.length && canOpenCourse(menu) ? {assignment, menu} : null;
}
function startAssignedCourse() {
  if (!args.plan_launch || !profile || planLaunchHandled || stage !== "menu") return false;
  const symbolLevelAssigned = symbolAssignedLevel();
  if (symbolLevelAssigned) {
    // 地図記号名人：まず出題範囲の一覧を出す。チャレンジはそこから始める。
    planLaunchHandled = true;
    showSymbolList(symbolLevelAssigned);
    return true;
  }
  const course = assignedCourse();
  if (!course || cmCourseIsGraduated(course.menu)) return false;
  const {assignment, menu} = course;
  planLaunchHandled = true;
  if (attempt?.assignment === assignment.plan_item_id && attempt.menu === menu.menu_id
      && attempt.content_version === assignment.content_version) {
    showQuestion();
    readCurrent();
  } else {
    beginCourse(menu, null, assignment.plan_item_id, assignment.content_version);
  }
  return true;
}
function showMenu() {
  display("menu");
  $("level-hint").hidden = true;
  const age = ageValue();
  $("age").value = String(Math.min(age,11));
  $("age").disabled = Boolean(args.age);
  $("resume").hidden = !attempt || !canOpenCourse(menus.get(attempt.menu));
  const course = assignedCourse(), symbolAssigned = symbolAssignedLevel();
  $("assigned-course").hidden = !course && !symbolAssigned;
  if (symbolAssigned) {
    $("assigned-course").replaceChildren(courseButton("きょうの課題　地図記号名人（" + args.symbol_level_labels[symbolAssigned] + "）",
      `${args.symbol_test_count}問`, () => showSymbolList(symbolAssigned)));
  } else if (course) {
    const {assignment, menu} = course;
    $("assigned-course").replaceChildren(cmCourseButton(menu, "きょうの課題　"+menu.region_label,
      `1つの都道府県・${menu.planned_question_count}問`,
      () => beginCourse(menu, null, assignment.plan_item_id, assignment.content_version)));
  }
  // 地方ごとに、初級・中級・上級を別々にえらぶ。中級・上級は、同じ地方の1つ下の級を修了すると開く。
  const byLevel = new Map(args.levels.map(item => [item.level, availableCourses(item.level)]));
  const nationals = args.levels.map(item => (byLevel.get(item.level) || []).find(menu => menu.region === "all"))
    .filter(menu => canOpenCourse(menu));
  $("national-courses").replaceChildren(...nationals.map(menu => {
    const button = cmCourseButton(menu, `全国から 出題（${levelInfo(menuLevel(menu)).label}）`, "", () => beginCourse(menu, null));
    button.classList.add("secondary");
    return button;
  }));
  const base = byLevel.get(1) || [];
  $("courses").replaceChildren(...base.filter(menu => menu.region !== "all").flatMap(menu => courseAreas(menu).map(area => {
    const row = document.createElement("div");
    row.className = "area-row";
    const name = document.createElement("div");
    name.className = "area-name";
    const title = document.createElement("b");
    title.textContent = AREA_LABELS[area.key];
    const reading = document.createElement("small");
    reading.textContent = REGION_TEST_READINGS[area.key];
    name.append(title, reading);
    row.append(name, ...args.levels.map(item => {
      const levelMenu = (byLevel.get(item.level) || []).find(entry => entry.region === menu.region);
      if (!levelMenu) {
        const empty = document.createElement("span");
        return empty;
      }
      const open = levelUnlocked(levelMenu);
      const button = cmCourseButton(levelMenu, (open ? "" : "🔒") + item.label, `${item.count}問`,
        () => beginCourse(levelMenu, area));
      button.setAttribute("aria-label", `${AREA_LABELS[area.key]}の${item.label}（${item.count}問）` + (open ? "" : "・まだ ひらいていない"));
      if (!open) {
        button.classList.add("level-locked");
        // おしたら、ひらく条件を伝える（ボタンは無効にしない）。
        button.onclick = () => {
          const hint = $("level-hint");
          hint.hidden = false;
          const shared = courseAreas(menu).map(entry => AREA_LABELS[entry.key]).join("・");
          hint.textContent = `${shared}の ${levelInfo(item.level - 1).label}を 修了すると、${item.label}が ひらくよ。`;
          hint.scrollIntoView({block: "nearest"});
        };
      }
      return button;
    }));
    return row;
  })));
}
function areaForAttempt() {
  const menu = menus.get(attempt.menu);
  const region = menu.region === "all"
    ? [...menus.values()].find(item => item.region !== "all" && item.prefectures.includes(attempt.pref))
    : menu;
  const areas = courseAreas(region);
  return areas.find(area=>area.key === attempt.area && area.ids.includes(attempt.pref))
    || areas.find(area=>area.ids.includes(attempt.pref));
}
function wake() {
  const playingRegions = stage === "region-test" && regionTest &&
    (regionTest.index < regionTest.order.length - 1 ||
      (regionTest.index === regionTest.order.length - 1 && regionTest.answer === null));
  if (document.hidden || (!(stage === "game" && attempt) && !playingRegions)) return;
  clearTimeout(idleTimer);
  const now = Date.now();
  if (activeSince !== undefined && now - lastActivity >= IDLE) stopTime();
  if (activeSince === undefined) activeSince = now;
  lastActivity = now;
  idleTimer = setTimeout(() => { stopTime(); persist(); }, IDLE);
}
function stopTime() {
  clearTimeout(idleTimer);
  const round = stage === "region-test" ? regionTest : attempt;
  if (activeSince === undefined || !round) return;
  let cursor = activeSince;
  const end = Math.min(Date.now(), lastActivity + IDLE);
  while (cursor < end) {
    const next = Math.min(cursor + IDLE, end);
    round.intervals.push([new Date(cursor).toISOString(),new Date(next).toISOString()]);
    cursor = next;
  }
  activeSince = undefined;
}
function current() { return attempt; }
function placed() { return attempt.actions.some(a => a.type === "placement" && a.target === attempt.pref); }
function containsHint() { return attempt.actions.some(a => a.type === "hint"); }
function info() { return args.discovery[attempt.pref]; }
// 級のある版。1つの県で見せるタブ・カード・問題は、選んだ級までのもの。
const STORY_TABS = ["coast","industry","factory","transport","nature"];
const TAB_BUTTON_LABELS = {capital:"★ 県庁",land:"● 地形",coast:"🏝 海・島",industry:"産業・特産品",
  factory:"🏭 工業",transport:"🚄 交通",nature:"🌲 国立公園"};
function levelAttempt() { return attempt?.content_version === args.version; }
function attemptLevel() { return menuForVersion(attempt.menu, attempt.content_version)?.level || 1; }
function visibleTabs() {
  return levelAttempt() ? info().level_tabs[attemptLevel()] : ["capital","land","industry"];
}
function isStoryView(view) { return STORY_TABS.includes(view); }
function levelStories(item, view) {
  const level = attemptLevel(), byKey = new Map(item.industry_stories.map(story => [story.key, story]));
  return item.level_stories
    .map(story => story.ref ? {...byKey.get(story.ref), level:story.level, tab:story.tab} : story)
    .filter(story => story.name && story.tab === view && story.level <= level);
}
function levelExtras(item) {
  if (!levelAttempt()) return [];
  const level = attemptLevel();
  return (item.land_extras || []).filter(extra => extra.level <= level);
}
function levelPool(item) {
  const byId = new Map(Object.values(item.question_pool).flat().map(q => [q.id, q]));
  const level = attemptLevel();
  return item.level_pool.map(q => q.ref ? {...byId.get(q.ref), level:q.level, skill:q.skill} : q)
    .filter(q => q.id && q.level <= level);
}
function levelQuizQuestions() {
  const item = info(), pool = levelPool(item), slots = item.level_slots[attemptLevel()];
  if (!attempt.quiz_ids) {
    const counts = load("quiz-counts") || {}, chosen = [];
    for (const skill of slots) {
      const group = pool.filter(q => q.skill === skill && !chosen.includes(q.id));
      const least = Math.min(...group.map(q => counts[q.id] || 0));
      const priority = cmPriorityGroup(group, counts);
      const candidates = priority.length ? priority : group.filter(q => (counts[q.id] || 0) === least);
      chosen.push(candidates[Math.floor(Math.random() * candidates.length)].id);
    }
    for (const id of chosen) counts[id] = (counts[id] || 0) + 1;
    save("quiz-counts", counts);
    attempt.quiz_ids = chosen;
  }
  return attempt.quiz_ids.map(id => pool.find(q => q.id === id));
}
function quizQuestions() {
  if (levelAttempt()) return levelQuizQuestions();
  if (attempt.content_version === args.previous_version) return info().previous_questions;
  const pool = info().question_pool;
  // Attempts begun before rotation keep their fixed questions.
  if (!pool || (!attempt.quiz_ids && attempt.questions.length)) return info().questions;
  // Attempts begun with the 3-question version keep its skill order.
  const skills = attempt.content_version === args.legacy_version ? args.legacy_quiz_skills : args.quiz_skills;
  // (The 4-question version and the version before it share this pool and order.)
  if (!attempt.quiz_ids) attempt.quiz_ids = chooseQuizIds(pool, skills);
  return attempt.quiz_ids.map((id, i) => pool[skills[i]].find(q => q.id === id) || pool[skills[i]][0]);
}
// 出題の優先（2026-12-17、ちょこまな共通）：
// ①やったことない問題（まだ出していない・答えていない）と前回まちがえた問題を先に（その中はランダム）。
// ②次に、正解したことはあるが正解率が低い問題（80%未満）を正解率の低い順に。③その次に、しばらく出ていない問題（最後に答えた日が古い順）。
function cmResultEntry(value) { return value && typeof value === "object" ? value : null; }
function cmPriorityKey(id, results, asked = true) {
  const r = cmResultEntry(results[id]);
  if (!asked || !r || r.last === false) return [0, Math.random()];
  if (r.n && r.c / r.n < 0.8) return [1, r.c / r.n];
  return [2, r.t || 0];
}
function cmPriorityOrder(ids, results, askedOf = () => true) {
  const keyed = ids.map(id => [cmPriorityKey(id, results, askedOf(id)), id]);
  return keyed.sort((a, b) => a[0][0] - b[0][0] || a[0][1] - b[0][1]).map(x => x[1]);
}
function cmPriorityGroup(group, counts) {
  const results = load("quiz-results") || {};
  const first = cmPriorityOrder(group.map(q => q.id), results, id => (counts[id] || 0) > 0)[0];
  return group.filter(q => q.id === first);
}
// 県章名人も同じ順でえらぶ。
function cmPriorityFirst(ids, results) { return cmPriorityOrder(ids, results); }
function cmRecordResult(key, id, ok) {
  const results = load(key) || {}, old = cmResultEntry(results[id]) || {n:0, c:0};
  results[id] = {n:old.n + 1, c:old.c + (ok ? 1 : 0), last:ok, t:Date.now()};
  save(key, results);
}
// Least-asked question first in each group (ties at random), so every landform and industry comes up.
function chooseQuizIds(pool, skills) {
  const counts = load("quiz-counts") || {};
  const ids = skills.map(skill => {
    const group = pool[skill];
    const least = Math.min(...group.map(q => counts[q.id] || 0));
    const priority = cmPriorityGroup(group, counts);
    const candidates = priority.length ? priority : group.filter(q => (counts[q.id] || 0) === least);
    return candidates[Math.floor(Math.random() * candidates.length)].id;
  });
  for (const id of ids) counts[id] = (counts[id] || 0) + 1;
  save("quiz-counts", counts);
  return ids;
}
function canStartQuiz() {
  return attempt?.phase === "explore" && visibleTabs().filter(key => key !== "capital").every(didOpen);
}
function didOpen(key) { return attempt.actions.some(a => a.type === "explore" && a.feature === key); }
function showQuestion() {
  const pref = prefectures.get(attempt.pref);
  for (const phase of ["map","explore","quiz"]) $("phase-"+phase).hidden = attempt.phase !== phase;
  $("course").textContent = ({
    map:"1　ピースを はめる", explore:"2　地図を たんけん", quiz:"3　とくちょうに ちょうせん",
  })[attempt.phase];
  const total = menuForVersion(attempt.menu, attempt.content_version).planned_question_count;
  $("count").textContent = attempt.phase === "quiz" ? `${attempt.questions.length} / ${total}` : "";
  display("game");
  if (attempt.phase === "map") {
    armed = false;
    drag = null;
    keyboard = -1;
    const [x,y,w,h] = pref.bounds;
    const scale = Math.min(96/w, 70/h);
    const left = (120-w*scale)/2-x*scale, top = (90-h*scale)/2-y*scale;
    $("pieceLayer").setAttribute("transform", `translate(${left} ${top}) scale(${scale})`);
    $("piecePath").setAttribute("d", pref.path);
    zoomed = attempt.mapZoomed ?? (menus.get(attempt.menu).region !== "all");
    $("ghost").setAttribute("d", pref.path);
    $("ghost").setAttribute("visibility","hidden");
    $("feedback").textContent = "ドラッグするか、ピースと置く場所を順にタップ。";
    drawQuestion();
    updateMap();
  } else if (attempt.phase === "explore") {
    drawExplore(pref);
  } else {
    drawQuiz();
  }
  wake();
  persist();
}
function updateMap() {
  const area = areaForAttempt();
  let box = BOARD;
  if (zoomed) {
    const members = area.ids.map(id => prefectures.get(id).bounds);
    const x0 = Math.min(...members.map(b=>b[0]))-18, y0 = Math.min(...members.map(b=>b[1]))-18;
    const w = Math.max(...members.map(b=>b[0]+b[2]))+18-x0, h = Math.max(...members.map(b=>b[1]+b[3]))+18-y0;
    box = [x0,y0,w,h].join(" ");
  }
  $("map").setAttribute("viewBox", box);
  $("inset").style.display = zoomed ? "none" : "";
  $("board-label").textContent = zoomed ? AREA_LABELS[area.key] + "の地図" : "日本全体";
  $("zoom").textContent = zoomed ? "全国の地図" : "地方の地図";
}
function drawQuestion() {
  const solved = placed();
  const hint = !solved && containsHint();
  const highlight = !solved && keyboard >= 0 ? [...paths.keys()][keyboard] : null;
  $("placement-recall").hidden = !solved;
  $("prompt").hidden = $("placement-tray").hidden = $("feedback").hidden = solved;
  $("placement-map").classList.toggle("is-placed",solved);
  $("map").setAttribute("tabindex",solved ? "-1" : "0");
  $("map").setAttribute("aria-label",solved
    ? "日本地図。正しくはめた都道府県が色で示されています。"
    : "日本地図。地図にピースをはめる。矢印キーで候補を移動し、Enterでおく。");
  for (const [id,path] of paths) {
    path.classList.toggle("found", solved && id === attempt.pref);
    path.classList.toggle("hinted", hint && id === attempt.pref);
    path.classList.toggle("keyboard", id === highlight);
  }
  $("piece").setAttribute("aria-pressed", String(!!armed));
  $("hint").disabled = hint;
  $("zoom").disabled = attempt.actions.length >= 195;
}
function put(target) {
  if (attempt?.phase !== "map" || placed()) return;
  wake();
  const actions = attempt.actions;
  if (actions.length >= 195 && target !== attempt.pref) {
    $("feedback").textContent = "ヒントで 場所を たしかめよう。";
    return;
  }
  actions.push({type:"placement", target, at:time()});
  armed = false;
  diagnostic("piece_placement",{onMapLand:target!==null});
  if (target === attempt.pref) {
    drawQuestion();
    $("recall-prompt").focus();
    readCurrent();
  } else {
    drawQuestion();
    $("feedback").textContent = "まだ はまらないね。形や となりを 見くらべよう。";
    speakText($("feedback").textContent);
  }
  persist();
}
function revealPrefecture() {
  if (attempt?.phase !== "map" || !placed()) return;
  attempt.phase = "explore";
  attempt.view = "capital";
  attempt.actions.push({type:"explore",feature:"capital",at:time()});
  showQuestion();
  $("pref-name").focus();
  readCurrent({announcePrefecture:true});
}
const INDUSTRY_ICONS = {
  cow:'<path fill="#fffaf0" d="M5 9 2 5l6 1 2-3h4l2 3 6-1-3 5v6a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4Z"/><path fill="#bf7651" d="M5 9l3-2 2 4-3 3H5Zm10-2 3 1 1 3-4 2-2-3Z"/><rect x="7" y="13" width="10" height="6" rx="3" fill="#f4b6ae"/><path d="M10 16h.1m3.9 0h.1"/>',
  apple:'<path fill="#e46649" d="M12 8c4-4 10-1 9 5s-4 9-9 7c-5 2-8-1-9-7S8 4 12 8Z"/><path d="M12 8c0-3-1-4-2-5m2 4c1-3 4-4 7-3-1 2-4 3-7 3" fill="#82aa60"/>',
  citrus:'<path fill="#eea453" d="M3 13c0-5 4-7 9-7s9 2 9 7-4 8-9 8-9-3-9-8Z"/><path fill="#83a661" d="M12 6c0-2 3-4 7-4-1 3-3 4-7 4Z"/>',
  fruit:'<path fill="#f4a770" d="M12 7c4-4 9 0 9 4 0 5-4 9-9 11-5-2-9-6-9-11 0-4 5-8 9-4Z"/><path d="M12 7c-1-3 3-5 6-4-1 2-3 4-6 4m0 0c-3 4-3 8 0 12"/>',
  cherry:'<circle cx="7" cy="16" r="4" fill="#e65c5b"/><circle cx="17" cy="17" r="4" fill="#e65c5b"/><path d="M7 12c5-3 5-6 5-10 2 5 5 6 5 11m-5-9c3-2 6-2 9-1"/>',
  grape:'<path d="M12 7c0-2 1-4 4-5"/><g fill="#a785c1"><circle cx="8" cy="10" r="4"/><circle cx="16" cy="10" r="4"/><circle cx="12" cy="14" r="4"/><circle cx="12" cy="18" r="3"/></g>',
  rice:'<path d="M6 22c4-2 8-6 9-17"/><g fill="#e5b955"><path d="M14 10c-5 0-6-3-6-6 4 1 6 2 6 6Zm-2 5c-5 0-7-2-7-5 5 0 7 2 7 5Zm4-7c1-4 3-5 6-6-1 4-3 6-6 6Zm-2 6c2-4 4-5 8-5-1 4-4 5-8 5Zm-3 5c2-4 5-5 9-5-2 4-5 5-9 5Z"/></g>',
  leaf:'<path fill="#83b375" d="M3 19C2 7 13 4 21 4c-1 10-5 16-15 15Z"/><path d="M3 21 17 9m-7 6v-4m3 2h4"/>',
  root:'<path fill="#c98a64" d="M16 7c4 4 3 6-1 10-3 3-6 4-12 5 1-6 2-9 5-12 4-4 6-5 8-3Z"/><path d="m16 7 3-5m-1 6 4-2m-13 7 2 2m-5 2 2 2"/>',
  tea:'<path fill="#c9e1ab" d="M4 11h14l-1 7a4 4 0 0 1-4 3H9a4 4 0 0 1-4-3Z"/><path d="M18 12h2a2 2 0 0 1 0 4h-2M8 8c2-3-1-4 1-6m4 6c2-3-1-4 1-6"/>',
  fish:'<path fill="#72b6d7" d="M2 12c4-6 10-7 15-2l5-4v12l-5-4c-5 5-11 4-15-2Z"/><path d="M7 11h.1m4-3c2 2 2 6 0 8"/>',
  shell:'<path fill="#ebbb99" d="M3 11a9 9 0 0 1 18 0l-7 9h-4Z"/><path d="m7 8 4 11m2-14-1 14m6-11-5 11"/>',
  pearl:'<path fill="#d7b3d6" d="M2 12c2-7 18-7 20 0l-5 7H7Z"/><circle cx="12" cy="11" r="4" fill="#fffaf4"/>',
  crab:'<path fill="#ec8870" d="M5 13c0-4 4-6 7-6s7 2 7 6-4 5-7 5-7-1-7-5Z"/><path d="m5 12-3-2V6m17 6 3-2V6M7 17l-4 4m14-4 4 4m-11-10h.1m3.9 0h.1"/>',
  melon:'<circle cx="12" cy="13" r="8" fill="#b7ca76"/><path d="M12 5V2m-4 0h8M5 11l10 9M8 6l11 10M6 17 16 6m-6 14 10-10"/>',
  onion:'<path fill="#edba7b" d="M12 5c2 4 8 5 8 10 0 4-3 6-8 6s-8-2-8-6c0-5 6-6 8-10Z"/><path d="M12 6V2m0 6c-5 4-6 8-2 11m2-11c5 4 6 8 2 11"/>',
  greenhouse:'<path fill="#daead6" d="M2 21v-9l10-8 10 8v9Z"/><path d="M12 4v17M2 12h20m-15 9v-7m10 7v-7"/>',
  seaweed:'<path fill="#91aa76" d="M5 21c4-6-4-10 0-16 5 3 5 7 4 11 4-3 0-9 3-14 5 2 5 7 3 11 3-2 3-5 6-7 2 7-4 12-7 15Z"/>',
  mushroom:'<path fill="#c8895e" d="M2 12c0-6 4-9 10-9s10 3 10 9Z"/><path fill="#fdf2cc" d="M9 12h6l2 7c-3 3-7 3-10 0Z"/>',
  cane:'<path d="M9 22c3-6 4-13 4-21m-1 8c-1-3-5-5-9-4m9 5c3-4 6-5 9-4m-11 9c-2-3-5-4-8-3m8 4c4-4 7-4 11-3" stroke="#5c8737" stroke-width="2.3"/>',
};
const FACT_WIDTH = 560, FACT_HEIGHT = 330;
function svgNode(tag, attrs = {}) {
  const node = document.createElementNS(SVG,tag);
  for (const [name,value] of Object.entries(attrs)) node.setAttribute(name,value);
  return node;
}
function featureControl(node, label, action) {
  node.setAttribute("tabindex","0");
  node.setAttribute("role","button");
  node.setAttribute("aria-label",label);
  node.append(Object.assign(svgNode("title"),{textContent:label}));
  node.onclick = action;
  node.onkeydown = event => {
    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); action(); }
  };
  return node;
}
function renderFactNeighbors(pref, item, transform, toMap, scale, tx, ty) {
  const shapes = $("fact-neighbors"), labels = $("fact-neighbor-names");
  if (shapes.dataset.prefecture === pref.id) return;
  shapes.dataset.prefecture = pref.id;
  shapes.replaceChildren();
  labels.replaceChildren();
  const land = item.land_neighbors.map(id => prefectures.get(id));
  const sea = item.sea_neighbors.map(id => prefectures.get(id));
  $("nearby-prefectures").hidden = !land.length && !sea.length;
  $("land-neighbor-list").hidden = !land.length;
  $("sea-neighbor-list").hidden = !sea.length;
  $("land-neighbor-list").textContent = "県境を接する："+land.map(p => p.name).join("・");
  $("sea-neighbor-list").textContent = "海をはさんで近い："+sea.map(p => p.name).join("・");
  const focus = $("fact-shape");
  const used = [];
  const point = new DOMPoint();
  const contains = (path, x, y) => {
    point.x = (x-tx)/scale;
    point.y = (y-ty)/scale;
    return path.isPointInFill(point);
  };
  const paths = [...land,...sea].map(neighbor => {
    const path = svgNode("path",{d:neighbor.path,transform,class:"neighbor-shape","fill-rule":"evenodd"});
    shapes.append(path);
    return [neighbor,path];
  });
  for (const [neighbor,path] of paths) {
    const [bx,by,bw,bh] = neighbor.bounds;
    const [x0,y0] = toMap([bx,by]), [x1,y1] = toMap([bx+bw,by+bh]);
    const half = neighbor.name.length*8.5;
    const left = Math.max(x0,half+4), right = Math.min(x1,FACT_WIDTH-half-4);
    const top = Math.max(y0,12), bottom = Math.min(y1,FACT_HEIGHT-12);
    const centerX = (left+right)/2, centerY = (top+bottom)/2;
    let best = null;
    // Prefer a position fully inside the visible neighbor, away from the selected prefecture.
    for (let y=top; y<=bottom; y+=8) {
      for (let x=left; x<=right; x+=8) {
        if (!contains(path,x,y) || contains(focus,x,y)) continue;
        if (used.some(p => Math.abs(p.x-x) < p.half+half+4 && Math.abs(p.y-y)<20)) continue;
        const sides = [x-half,x+half];
        const covered = sides.filter(edge => contains(path,edge,y)).length;
        const crossed = sides.filter(edge => contains(focus,edge,y)).length;
        const score = covered*40-crossed*65-Math.hypot(x-centerX,y-centerY)*.32;
        if (!best || score>best.score) best = {x,y,half,score};
      }
    }
    if (!best) continue;
    used.push(best);
    const label = svgNode("text",{x:best.x,y:best.y,class:"neighbor-name",
      "dominant-baseline":"central","text-anchor":"middle"});
    label.textContent = neighbor.name;
    labels.append(label);
  }
}

function mapWater(pref, item, toMap, scale, tx, ty) {
  const water = $("fact-water");
  if (water.dataset.prefecture === pref.id) return;
  water.dataset.prefecture = pref.id;
  water.replaceChildren();
  const paths = [$("fact-shape"), ...$("fact-neighbors").children];
  const point = new DOMPoint();
  const onLand = (x,y) => {
    point.x = (x-tx)/scale;
    point.y = (y-ty)/scale;
    return paths.some(path => path.isPointInFill(point));
  };
  const labels = [];
  for (const sea of item.seas) {
    const [nearX,nearY] = toMap(sea.point);
    const narrow = sea.name.endsWith("湾");
    const step = narrow ? 4 : 8;
    const half = (narrow ? 6 : 8)*sea.name.length;
    const x0 = Math.min(FACT_WIDTH-half-8,Math.max(half+8,nearX));
    const y0 = Math.min(FACT_HEIGHT-18,Math.max(18,nearY));
    let nearest = Infinity, location;
    for (let y = Math.max(18,y0-48); y <= Math.min(FACT_HEIGHT-18,y0+48); y += step) {
      for (let x = Math.max(half+8,x0-64); x <= Math.min(FACT_WIDTH-half-8,x0+64); x += step) {
        if ([-half,0,half].some(dx => [-7,7].some(dy => onLand(x+dx,y+dy)))) continue;
        if (labels.some(label => Math.abs(x-label.x)<half+label.half+10 && Math.abs(y-label.y)<23)) continue;
        const distance = Math.hypot(x-x0,y-y0);
        if (distance < nearest) { nearest = distance; location = {x,y,half}; }
      }
    }
    if (!location) continue;
    labels.push(location);
    const label = svgNode("text",{x:location.x,y:location.y,class:narrow?"sea-name bay-name":"sea-name",
      "text-anchor":"middle","dominant-baseline":"central"});
    label.textContent = sea.name;
    water.append(label);
  }
}

// 地形や産業の紹介は、タブを開くたびに順番を入れかえる（いつも同じものから紹介されて、
// それだけが頭に残らないように）。同じタブを見ているあいだは順番を変えない。
function visitOrder(list, salt) {
  let h = 2166136261;
  for (const c of String(attempt.orderSeed || attempt.id)+":"+attempt.pref+":"+salt) { h ^= c.charCodeAt(0); h = Math.imul(h,16777619)>>>0; }
  const rnd = () => { h ^= h<<13; h>>>=0; h ^= h>>>17; h ^= h<<5; h>>>=0; return h/4294967296; };
  const out = [...list];
  for (let i = out.length-1; i > 0; i--) { const j = Math.floor(rnd()*(i+1)); [out[i],out[j]] = [out[j],out[i]]; }
  return out;
}
function mapStories(item, view = attempt.view) {
  const stories = visitOrder(levelAttempt() ? levelStories(item, view) : item.industry_stories, view);
  return stories.map((story,index)=>({...story, number:index+1}));
}
function selectedMapStory(stories) {
  return stories.find(story=>story.key===attempt.mapStory) || stories[0];
}
function selectMapStory(key, focusChoice = true) {
  if (attempt?.phase !== "explore" || !isStoryView(attempt.view)) return;
  const item = info();
  if (!mapStories(item).some(story=>story.key===key)) return;
  wake();
  attempt.mapStory = key;
  renderFactMap(prefectures.get(attempt.pref),item,attempt.view);
  showMapAndPhoto();
  if (focusChoice) $("map-industry-shortcuts").querySelector(`button[data-story="${key}"]`)?.focus({preventScroll:true});
  readCurrent();
  persist();
}
function renderIndustryShortcuts(pref, stories, active) {
  const shortcuts = $("map-industry-shortcuts");
  $("fact-map-panel").classList.toggle("has-industry-shortcuts",Boolean(active));
  shortcuts.hidden = !active;
  if (!active) return;
  if (shortcuts.dataset.prefecture !== pref.id+":"+attempt.view+":"+(attempt.orderSeed||"")) {
    shortcuts.dataset.prefecture = pref.id+":"+attempt.view+":"+(attempt.orderSeed||"");
    shortcuts.replaceChildren(...stories.map(story=>{
      const pick = document.createElement("button");
      pick.type = "button";
      pick.className = "secondary";
      pick.dataset.story = story.key;
      pick.textContent = `${story.number}. ${story.name}`;
      pick.onclick = () => selectMapStory(story.key);
      return pick;
    }));
  }
  for (const pick of shortcuts.children) pick.setAttribute("aria-pressed",String(pick.dataset.story===active.key));
}

function factMapProjection(pref) {
  // Tokyo's remote islands make mainland landmarks too small in the national bounds.
  const [x,y,w,h] = pref.id === "13" ? [346,344,32,21] : pref.bounds;
  const scale = Math.min((FACT_WIDTH-144)/w,(FACT_HEIGHT-92)/h);
  const tx = FACT_WIDTH/2-(x+w/2)*scale, ty = FACT_HEIGHT/2-(y+h/2)*scale;
  return {scale,tx,ty,transform:`translate(${tx} ${ty}) scale(${scale})`,
    toMap:([px,py])=>[tx+px*scale,ty+py*scale]};
}
// Reserve boxes in viewBox coordinates so the layout scales without introducing collisions.
function reserveMapPosition(point, width, height, occupied) {
  const [x,y] = point;
  const inside = (cx,cy) => cx-width/2 >= 4 && cx+width/2 <= FACT_WIDTH-4 &&
    cy-height/2 >= 4 && cy+height/2 <= FACT_HEIGHT-4;
  const free = (cx,cy) => inside(cx,cy) && !occupied.some(box =>
    Math.abs(cx-box.x)*2 < width+box.width+6 && Math.abs(cy-box.y)*2 < height+box.height+6);
  let position = free(x,y) ? [x,y] : null;
  for (let radius=12; !position && radius<=120; radius+=12) {
    for (let step=0; step<12; step++) {
      const angle = -Math.PI/2 + step*Math.PI/6;
      const cx = x+Math.cos(angle)*radius, cy = y+Math.sin(angle)*radius;
      if (free(cx,cy)) { position=[cx,cy]; break; }
    }
  }
  if (position) occupied.push({x:position[0],y:position[1],width,height});
  return position;
}

function addMapLeader(from, to, offset) {
  const [x1,y1] = from, [x2,y2] = to;
  const distance = Math.hypot(x2-x1,y2-y1);
  if (distance <= offset+5) return;
  const end = 1-offset/distance;
  $("fact-leaders").append(
    svgNode("line",{x1,y1,x2:x1+(x2-x1)*end,y2:y1+(y2-y1)*end,class:"map-leader"}),
    svgNode("circle",{cx:x1,cy:y1,r:2.4,class:"map-leader-dot"}));
}

function renderTerrainLabels(features, occupied) {
  for (const {name,point,kind,primary} of features) {
    const size = primary ? 19 : 17;
    const width = name.length*size+4;
    const offset = kind==="peak" ? 28 : 13;
    const position = reserveMapPosition([point[0],point[1]-offset],width,size+4,occupied);
    if (!position) continue;
    const label = svgNode("text",{x:position[0],y:position[1],
      class:"place-reference "+(primary?"primary-land":"secondary-land")+" "+kind+"-name",
      style:`font-size:${size}px`,"text-anchor":"middle","dominant-baseline":"central"});
    label.textContent = name;
    if (Math.hypot(position[0]-point[0],position[1]-point[1]+offset)>16) {
      addMapLeader(point,position,12);
    }
    $("fact-terrain-labels").append(label);
  }
}

function renderIndustryMap(pref,item,projection,occupied) {
  const {toMap} = projection;
  const stories = mapStories(item);
  const active = selectedMapStory(stories);
  renderIndustryShortcuts(pref,stories,active);
  renderIndustryStories(pref,stories,active);
  const regions = $("fact-product-regions"), pins = $("fact-pins");
  // Shinkansen and roads are drawn as lines; the active one is thicker and on top.
  for (const story of [...stories.filter(s=>s!==active), active]) {
    if (!story.line) continue;
    $("fact-routes").append(svgNode("polyline",{points:story.line.map(p=>toMap(p).join(",")).join(" "),
      class:"map-route"+(story===active?" active":"")}));
  }
  const sites = stories.map(story=>({story,label:story.place.label,point:story.place.point}));
  for (const {story,label,point} of sites) {
    const selected = story===active;
    const origin = toMap(point);
    const [cx,cy] = origin;
    if (story.place) regions.append(svgNode("circle",{cx,cy,r:selected?16:10,
      class:"map-production-region"+(selected?" active":"")}));
    const position = reserveMapPosition(origin,28,28,occupied);
    if (!position) continue;
    addMapLeader(origin,position,12);
    const marker = svgNode("g",{class:"production-marker"+(selected?" active":""),
      transform:`translate(${position.join(" ")})`});
    marker.append(svgNode("circle",{r:selected?13:11}),Object.assign(svgNode("text",{
      "font-size":selected?17:15,"text-anchor":"middle","dominant-baseline":"central",
    }),{textContent:String(story.number)}));
    pins.append(featureControl(marker,story.name+"："+label,()=>selectMapStory(story.key)));
  }
  $("industry-key-symbol").innerHTML = INDUSTRY_ICONS[active.icon] || '<circle cx="12" cy="12" r="7" fill="#83c6a2"/>';
  $("industry-name").textContent = active.name;
  $("map-caption").textContent = active.line ? `${active.number}. ${active.name}：紫の線` :
    active.place.label === active.name ? `${active.number}. ${active.name}` :
    `${active.number}. ${active.name}：${active.place.label}（代表地）`;
}

function renderFactMap(pref, item, selected) {
  const projection = factMapProjection(pref);
  const {scale,tx,ty,transform,toMap} = projection;
  const industry = isStoryView(selected);
  $("map-industry-shortcuts").hidden = true;
  $("fact-map-panel").classList.remove("has-industry-shortcuts");
  $("fact-map").classList.toggle("terrain-context",industry);
  $("fact-shape").setAttribute("d",pref.path);
  $("fact-shape").setAttribute("transform",transform);
  renderFactNeighbors(pref,item,transform,toMap,scale,tx,ty);
  mapWater(pref,item,toMap,scale,tx,ty);
  if (!industry) renderIndustryShortcuts(pref);
  const extent = $("fact-land-extent");
  extent.setAttribute("hidden","");
  for (const id of ["fact-routes","fact-rivers","fact-peaks","fact-product-regions","fact-leaders","fact-terrain-labels","fact-pins","relief-controls"]) $(id).replaceChildren();
  $("relief-controls").hidden = $("relief-list-title").hidden = selected !== "land";
  $("terrain-key-group").hidden = selected === "capital";
  $("industry-key-group").hidden = !industry;
  $("capital-key-group").hidden = selected !== "capital";
  if (selected === "capital") {
    $("map-caption").textContent = "";
    const pin = svgNode("g",{class:"capital-point",transform:`translate(${toMap(item.capital_point).join(" ")})`});
    pin.append(svgNode("circle",{r:10}),Object.assign(svgNode("text",
      {"font-size":13,"dominant-baseline":"central","text-anchor":"middle"}),{textContent:"★"}));
    const [capitalX] = toMap(item.capital_point);
    const left = capitalX+18+16*item.capital.length > FACT_WIDTH;
    const name = svgNode("text",{class:"capital-name",x:left?-14:14,y:0,
      "dominant-baseline":"central","text-anchor":left?"end":"start"});
    name.textContent = item.capital;
    pin.append(name);
    $("fact-pins").append(pin);
    return;
  }
  const terrain = renderTerrain(item,projection,industry);
  if (industry) {
    renderIndustryMap(pref,item,projection,terrain.occupied);
    renderTerrainLabels(terrain.labels,terrain.occupied);
  }
}

function renderTerrain(item,{transform,toMap},industry) {
  const extent = $("fact-land-extent"), overlay = item.land_overlay;
  const rivers = [...item.rivers.entries()].filter(([,river]) =>
    item.core_rivers.includes(river.name) && river.name !== overlay?.alias);
  const peaks = [...item.peaks.entries()].filter(([,peak]) => item.core_peaks.includes(peak.name));
  $("relief-controls").hidden = $("relief-list-title").hidden = industry || (!overlay && !rivers.length && !peaks.length);
  $("terrain-key-group").textContent = rivers.length && peaks.length ? "川・山と地形" : "地形";
  const extras = levelExtras(item);
  const order = visitOrder([
    ...(overlay ? [["main",0,item.land]] : []),
    ...rivers.map(([i,f])=>["river",i,f.name]),
    ...peaks.map(([i,f])=>["peak",i,f.name]),
    ...extras.map((f,i)=>["extra",i,f.name]),
  ], "land");
  // 最初に開く地形も、入れかえた順番のいちばん目にする（いつも主な地形から始めない）。
  if (!industry && !attempt.relief && order.length) attempt.relief = {kind:order[0][0], index:order[0][1]};
  const selectedRelief = industry ? null : attempt.relief;
  const mainRiver = rivers.find(([,feature]) => feature.name === item.land)?.[1];
  const mainPeak = peaks.find(([,feature]) => feature.name.startsWith(item.land))?.[1];
  const detail = selectedRelief?.kind==="river" ? rivers.find(([index])=>index===selectedRelief.index)?.[1] :
    selectedRelief?.kind==="peak" ? peaks.find(([index])=>index===selectedRelief.index)?.[1] :
    selectedRelief?.kind==="extra" ? extras[selectedRelief.index] : null;
  const hasRiver = Boolean(rivers.length || overlay?.kind === "river");
  const terrainKey = [
    overlay && overlay.kind !== "river" ? "色の範囲は目安" : "",
    hasRiver ? "青線は川" : "",
    peaks.length ? "山のマークは山頂" : "",
  ].filter(Boolean).join("・");
  if (industry) $("terrain-key-group").textContent = terrainKey;
  else $("map-caption").textContent = terrainKey;
  if (overlay) {
    extent.setAttribute("d",overlay.path);
    extent.setAttribute("transform",transform);
    const active = !industry && (!selectedRelief || selectedRelief.kind === "main");
    extent.setAttribute("class",overlay.kind === "river" ? "map-river"+(active ? " selected" : "") : "land-"+overlay.kind);
    // This group and the transformed clip share the same viewport coordinate space.
    // Applying the clip to the transformed path would transform the clip a second time.
    const clip = $("fact-land-clip");
    if (overlay.kind === "area" || overlay.kind === "river") clip.setAttribute("clip-path","url(#fact-clip)");
    else clip.removeAttribute("clip-path");
    extent.removeAttribute("hidden");
  }
  const [lx,ly] = toMap((mainPeak || mainRiver)?.point || item.land_point);
  const landLabel = svgNode("text",{
    x:Math.max(62,Math.min(FACT_WIDTH-62,lx)),y:Math.max(18,ly-(mainPeak ? 19 : 8)),
    class:"place-reference "+(detail && detail !== mainRiver && detail !== mainPeak ? "secondary-land" : "primary-land"),"text-anchor":"middle",
  });
  landLabel.textContent = item.land;
  if (!industry) $("fact-pins").append(landLabel);
  if (detail && detail !== mainRiver && detail !== mainPeak) {
    const [px,py] = toMap(detail.point);
    const label = svgNode("text",{x:Math.max(58,Math.min(FACT_WIDTH-58,px)),y:Math.max(17,py-18),
      class:"place-reference primary-land","text-anchor":"middle"});
    label.textContent = detail.name;
    $("fact-pins").append(label);
  }
  for (const [index, river] of rivers) {
    const path = svgNode("path",{d:river.path,transform,
      class:"map-river"+(detail===river || (!selectedRelief && mainRiver===river)?" selected":"")});
    if (industry) {
      $("fact-rivers").append(path);
    } else {
      const hit = svgNode("path",{d:river.path,transform,class:"river-hit"});
      const wrapper = svgNode("g");
      wrapper.append(path,hit);
      $("fact-rivers").append(featureControl(wrapper,river.name+"をみる",()=>openRelief("river",index)));
    }
  }
  // 山地・平野・湖など、級で足した地形。地図に番号つきのしるしを置く。
  extras.forEach((extra,index)=>{
    const pin = svgNode("g",{class:"map-extra"+(detail===extra?" selected":""),
      transform:`translate(${toMap(extra.point).join(" ")})`});
    pin.append(svgNode("circle",{r:10}),Object.assign(svgNode("text",{"font-size":12,"text-anchor":"middle",
      "dominant-baseline":"central"}),{textContent:"地"}));
    $("fact-peaks").append(industry ? pin : featureControl(pin,extra.name+"をみる",()=>openRelief("extra",index)));
  });
  for (const [index, peak] of peaks) {
    const pin = svgNode("g",{class:"map-peak"+(detail===peak || (!selectedRelief && mainPeak===peak)?" selected":""),
      transform:`translate(${toMap(peak.point).join(" ")})`});
    pin.append(svgNode("circle",{r:13}),
      svgNode("path",{class:"peak-back",d:"M-2 6 5-5 12 6Z"}),
      svgNode("path",{class:"peak-front",d:"M-11 7 -3-10 6 7Z"}),
      svgNode("path",{class:"peak-snow",d:"M-7-1 -3-9 1-1 -2-3 -4 0Z"}));
    $("fact-peaks").append(industry ? pin : featureControl(pin,peak.name+"をみる",()=>openRelief("peak",index)));
  }
  if (industry) {
    const occupied = [...$("fact-neighbor-names").children,...$("fact-water").children].map(label=>({
      x:Number(label.getAttribute("x")),y:Number(label.getAttribute("y")),
      width:label.textContent.length*16+4,height:20,
    }));
    for (const [,peak] of peaks) {
      const [x,y] = toMap(peak.point);
      occupied.push({x,y,width:26,height:26});
    }
    const labels = [
      {name:item.land,point:[lx,ly],kind:mainPeak?"peak":mainRiver || overlay?.kind==="river"?"river":"land",primary:true},
      ...rivers.filter(([,river])=>river!==mainRiver).map(([,river])=>({
        name:river.name,point:toMap(river.point),kind:"river",
      })),
      ...peaks.filter(([,peak])=>peak!==mainPeak).map(([,peak])=>({
        name:peak.name.split("＜")[0],point:toMap(peak.point),kind:"peak",
      })),
    ];
    return {occupied,labels};
  }
  const controls = order;
  for (const [kind,index,name] of controls) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary relief-"+(kind === "main" ? overlay.kind : kind);
    button.textContent = name;
    const active = selectedRelief ? selectedRelief.kind===kind && selectedRelief.index===index :
      kind==="main" || (kind==="river" && item.rivers[index]===mainRiver) ||
      (kind==="peak" && item.peaks[index]===mainPeak);
    button.setAttribute("aria-pressed",String(active));
    button.onclick = () => openRelief(kind,index);
    $("relief-controls").append(button);
  }
  renderLandCards(item,overlay,controls,selectedRelief,mainRiver,mainPeak);
}
// Landforms use the same layout as industries: shortcuts beside the map and one card per landform.
function landCardData(item,overlay,controls) {
  const extras = levelExtras(item);
  return controls.map(([kind,index,name],i)=>{
    if (kind==="extra") {
      const extra = extras[index];
      return {kind,index,name,number:i+1,label:extra.kind,reading:extra.reading,text:extra.text,photo:item.photos?.[name]};
    }
    const feature = kind==="river" ? item.rivers[index] : kind==="peak" ? item.peaks[index] : null;
    const label = kind==="river" ? "川" : kind==="peak" ? "山" : (overlay?.kind==="river" ? "川" : item.kind);
    const reading = kind==="main" ? item.land_reading : feature?.reading || "";
    const fallback = kind==="main" ? item.climate+"。" : kind==="peak" ? `標高は${feature.height}メートルです。` :
      `${item.name}の地図で、青い線で示した川です。`;
    return {kind,index,name,number:i+1,label,reading,text:item.land_notes?.[name]||fallback,photo:item.photos?.[name]};
  });
}
function renderLandCards(item,overlay,controls,selectedRelief,mainRiver,mainPeak) {
  const pref = prefectures.get(attempt.pref);
  const cards = landCardData(item,overlay,controls);
  const isActive = c => selectedRelief ? selectedRelief.kind===c.kind && selectedRelief.index===c.index :
    c.kind==="main" || (c.kind==="river" && item.rivers[c.index]===mainRiver) || (c.kind==="peak" && item.peaks[c.index]===mainPeak);
  const active = cards.find(isActive) || cards[0];
  $("relief-controls").hidden = $("relief-list-title").hidden = true;
  const shortcuts = $("map-industry-shortcuts"), host = $("land-stories");
  host.hidden = !cards.length;
  if (!cards.length) return;
  $("fact-map-panel").classList.add("has-industry-shortcuts");
  shortcuts.hidden = false;
  const key = pref.id+":land:"+cards.length+":"+(attempt.orderSeed||"");
  if (shortcuts.dataset.prefecture !== key) {
    shortcuts.dataset.prefecture = key;
    shortcuts.replaceChildren(...cards.map(c=>{
      const pick = document.createElement("button");
      pick.type = "button";
      pick.className = "secondary";
      pick.dataset.story = c.kind+":"+c.index;
      pick.textContent = `${c.number}. ${c.name}`;
      pick.onclick = () => openRelief(c.kind,c.index);
      return pick;
    }));
  }
  const hostKey = pref.id+":"+cards.length+":"+(attempt.orderSeed||"");
  if (host.dataset.prefecture !== hostKey) {
    host.dataset.prefecture = hostKey;
    host.replaceChildren(...cards.map(c=>{
      const card = document.createElement("section");
      card.className = "local-story";
      card.dataset.story = c.kind+":"+c.index;
      card.dataset.speech = `${c.reading || c.name}。${c.text}`;
      const category = document.createElement("p");
      category.className = "story-category";
      category.textContent = c.label;
      const heading = document.createElement("h4");
      const pick = document.createElement("button");
      pick.type = "button";
      pick.className = "story-pick";
      pick.textContent = `${c.number}. ${c.name}${c.reading && c.reading !== c.name ? `（${c.reading}）` : ""}`;
      pick.onclick = () => openRelief(c.kind,c.index);
      heading.append(pick);
      const text = document.createElement("p");
      text.textContent = c.text;
      const source = document.createElement("a");
      source.href = "https://maps.gsi.go.jp/";
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      source.textContent = "国土地理院｜地理院地図";
      card.append(category,heading,...(c.photo ? [photoFigure(c.photo)] : []),text,source);
      return card;
    }));
  }
  const activeKey = active.kind+":"+active.index;
  for (const pick of shortcuts.children) pick.setAttribute("aria-pressed",String(pick.dataset.story===activeKey));
  for (const card of host.children) {
    const on = card.dataset.story === activeKey;
    card.classList.toggle("active",on);
    card.querySelector("button").setAttribute("aria-pressed",String(on));
  }
}
// 選んだら、県名・地図・いまの写真が1画面に入るように、県名の位置まで画面を動かす。
// 初めて開いた直後は、外側の画面の高さがまだ広がっていないので、届かずに途中で止まることがある。
// 高さが変わったら、少しのあいだだけ、もう一度合わせ直す。
let mapTopUntil = 0, mapTopTimer;
function scrollMapTop(behavior) {
  $("pref-name").scrollIntoView({block:"start",behavior});
}
function showMapAndPhoto() {
  mapTopUntil = performance.now() + 1500;
  requestAnimationFrame(()=>scrollMapTop("smooth"));
}
function realignMapTop() {
  if (performance.now() > mapTopUntil) return;
  clearTimeout(mapTopTimer);
  mapTopTimer = setTimeout(()=>scrollMapTop("auto"), 150);
}
for (const type of ["touchstart","wheel"]) addEventListener(type, ()=>{ mapTopUntil = 0; }, {passive:true});
function openRelief(kind,index) {
  if (attempt?.phase !== "explore" || attempt.view !== "land") return;
  wake();
  attempt.relief = {kind,index};
  drawExplore(prefectures.get(attempt.pref));
  showMapAndPhoto();
  $("relief-controls").querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
  diagnostic("geography_detail",{type:kind});
  readCurrent();
  persist();
}
function speechAvailable() {
  return "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}
let waitingSpeech;
function japaneseVoice(voices) {
  const score = voice => {
    const name = `${voice.name} ${voice.voiceURI}`;
    return (/natural|neural|premium|enhanced|高品質/i.test(name) ? 100 : 0)
      + (/nanami|keita|google|日本語|kyoko|otoya/i.test(name) ? 12 : 0)
      + (voice.default ? 1 : 0);
  };
  return voices.filter(voice=>/^ja(?:[-_]|$)/i.test(voice.lang)).sort((a,b)=>score(b)-score(a))[0];
}
function setSpeechLock(locked, ms = 0) {
  clearTimeout(speechLockTimer);
  speechLockTimer = null;
  document.body.classList.toggle("speech-locked", locked);
  $("speech-lock-note").hidden = !locked;
  // 端末によって読み終わりの合図が来ないことがあるため、長さから見た時間で必ず解除する。
  if (locked) speechLockTimer = setTimeout(() => setSpeechLock(false), ms);
}
function cancelSpeech() {
  waitingSpeech = null;
  setSpeechLock(false);
  if (speechAvailable()) speechSynthesis.cancel();
}
// 「七光星（しちこうせい）」のような漢字＋よみがなは、よみがなだけを読み上げる。
function spokenReadings(text) {
  return text.replace(/[\u4e00-\u9fff々]+（([ぁ-ゟー]+)）/g, "$1");
}
function speakText(text, item = null, {explain = false} = {}) {
  if (stage === "menu" || quizListener || !autoVoice || !voiceVolume || !speechAvailable() || !text || document.hidden) return;
  const voices = speechSynthesis.getVoices();
  if (!voices.length) { waitingSpeech={text,item,explain}; return; }
  const voice = japaneseVoice(voices);
  if (!voice) {
    $("voice-label").textContent = "日本語音声なし";
    diagnostic("speech",{outcome:"error",code:"japanese-voice-unavailable"});
    return;
  }
  // Keep normal Japanese spelling and punctuation for the speech engine's phrasing.
  if (item) for (const [label,reading] of [[item.name,item.reading],[item.capital,item.capital_reading],
      [item.land,item.land_reading]]) {
    text = text.replaceAll(label+"（"+reading+"）",label);
  }
  const speech = new SpeechSynthesisUtterance(text);
  speech.voice = voice;
  const rate = VOICE_SPEEDS[voiceSpeed][1];
  speech.lang = voice.lang.replace("_","-"); speech.rate = rate;
  speech.volume = voiceVolume / 100;
  speech.onerror = event => {
    if (speechLockUtterance === speech) setSpeechLock(false);
    if (!["canceled","interrupted"].includes(event.error)) diagnostic("speech",{outcome:"error",code:event.error});
  };
  speech.onend = () => { if (speechLockUtterance === speech) setSpeechLock(false); };
  cancelSpeech();
  speechLockUtterance = explain ? speech : null;
  // 説明は最後まで聞いてから次へ進む（飛ばせない）。問題文の読み上げは止めない。
  if (explain) setSpeechLock(true, Math.max(4000, text.length * 260 / rate + 3000));
  speechSynthesis.resume?.();
  speechSynthesis.speak(speech);
}
let speechLockUtterance = null;
if (speechAvailable()) {
  speechSynthesis.addEventListener?.("voiceschanged",()=>{
    const pending = waitingSpeech;
    waitingSpeech = null;
    updateVoiceControl();
    if (pending) speakText(pending.text,pending.item,{explain:pending.explain});
  });
}
function updateVoiceControl() {
  const available = speechAvailable(), voices = available ? speechSynthesis.getVoices() : [];
  $("voice-toggle").disabled = !available;
  $("voice-toggle").checked = available && autoVoice;
  $("voice-volume").disabled = !available;
  $("voice-volume").value = String(voiceVolume);
  $("voice-volume-value").textContent = `${voiceVolume}%`;
  const speed = $("voice-speed");
  if (!speed.options.length) speed.append(...VOICE_SPEEDS.map(([label], index) => new Option(label, String(index))));
  speed.disabled = !available;
  speed.value = String(voiceSpeed);
  $("voice-label").textContent = !available ? "読み上げ未対応" :
    voices.length && !japaneseVoice(voices) ? "日本語音声なし" : "自動読み上げ";
}
function readCurrent({announcePrefecture = false} = {}) {
  if (stage === "symbol-list") { readSymbolListItem(); return; }
  if (stage === "region-test" && emblemTest()) {
    const target = regionTest.order[regionTest.index]?.key;
    const entry = regionTest.questions.at(-1);
    if (!target || !$("region-test-score").hidden) speakText($("region-test-score").textContent);
    else if (regionTest.answer === null) speakText(EMBLEM_TEST_PROMPT + " " +
      [...(entry?.choices || []).map(id => args.discovery[id].reading), "選んだ名前を言ってね"].join("。"));
    else speakText((regionTest.answer === target ? "せいかい。 " : "答えは、") + args.discovery[target].reading + "です。" +
      spokenReadings(args.discovery[target].emblem.meaning), null, {explain:true});
  } else if (stage === "region-test" && symbolTest()) {
    const target = regionTest.order[regionTest.index]?.key, item = args.symbols[target];
    if (!target || !$("region-test-score").hidden) speakText($("region-test-score").textContent);
    else if (regionTest.answer === null) speakText(markPlain(SYMBOL_TEST_PROMPT) + " " +
      [...regionTest.questions.at(-1).choices.map(id => args.symbols[id].reading), "選んだ名前を言ってね"].join("。"));
    else speakText((regionTest.answer === target ? "せいかい。 " : "答えは、") + markPlain(item.name).replace(/（.*/u, "") + "です。" +
      markPlain(item.origin), null, {explain:true});
  } else if (stage === "region-test") {
    const target = regionTest.order[regionTest.index]?.key;
    if (!target) speakText($("region-test-score").textContent);
    else if (regionTest.answer === null) speakText(REGION_TEST_PROMPT);
    else speakText((regionTest.answer === target ? "せいかい。 " : "答えは、") + REGION_TEST_READINGS[target] + "です。");
  } else if (stage === "game" && attempt?.phase === "map") {
    speakText(placed() ? $("recall-prompt").textContent :
      $("board-label").textContent+"。ピースを、地図のぴったりの場所へ。ドラッグするか、ピースと置く場所を順にタップ。");
  } else if (stage === "game" && attempt?.phase === "explore") {
    const item = info();
    if (attempt.view === "capital") {
      const prefecture = item.reading || item.name;
      const capital = item.capital_reading || item.capital;
      const introduction = announcePrefecture ? `これは${prefecture}です。` : "";
      const emblem = item.emblem ? `${prefecture}の${item.emblem.reading}は、このマークです。${spokenReadings(item.emblem.meaning || "")}` : "";
      speakText(`${introduction}${prefecture}の県庁所在地は、${capital}です。${emblem}`,item,{explain:true});
    } else if (isStoryView(attempt.view)) {
      const {name, reading, intro} = selectedMapStory(mapStories(item));
      speakText(`${reading || name}。${intro}`,item,{explain:true});
    } else if (attempt.view === "land" && $("land-stories").querySelector(".local-story.active")) {
      speakText($("land-stories").querySelector(".local-story.active").dataset.speech,item,{explain:true});
    } else {
      speakText([$("fact-title").textContent,$("fact-text").textContent].filter(Boolean).join("。"),item,{explain:true});
    }
  } else if (stage === "game" && attempt?.phase === "quiz") {
    const entry = attempt.questions.at(-1), q = quizQuestions()[attempt.questions.length-1], prefecture = info();
    const prompt = q.prompt.replaceAll(prefecture.name, prefecture.reading || prefecture.name);
    const text = entry.choice !== undefined ? spokenReadings($("quiz-feedback").textContent) :
      prompt + " " + [...entry.options.map(key=>choiceVoiceForms(q.options[Number(key)])[0]),
        q.skill === "emblem" ? "選んだ答えを言ってね" : "選んだ名前を言ってね"].join("。");
    speakText(text,prefecture,{explain:entry.choice !== undefined});
  } else if (stage === "result" && medalResult) {
    speakText($("medal-score").textContent,medalResult.info);
  }
}
function updateMedal() {
  if (!medalResult) return;
  const {grade,mode,regionTest:regions,emblems,symbols} = medalResult;
  const label = {gold:"金",silver:"銀",bronze:"銅",white:"白"}[grade];
  const pendingSave = mode==="saving";
  $("medal-stamp").className = "medal-stamp "+grade;
  $("medal-tier").textContent = label;
  $("medal-title").textContent = mode==="saved" ? `${label}メダルを ゲット！` :
    mode==="local" ? `${label}メダル！` : symbols ? "地図記号名人 クリア！" : emblems ? "県章名人 クリア！" : regions ? "日本列島の種類 クリア！" : "都道府県たんけん クリア！";
  const status = ({saved:"ちょこまなの「今日の成果」に保存しました。",saving:"メダルを ちょこまなに保存しています。",
    retry:"同期できませんでした。記録は端末に残っています。再同期できます。",
    relink:"ちょこまなから開き直すと、この記録を送れます。",
    invalid:"記録形式を確認できません。記録は端末に残っています。",
    local:"この端末の記録です。" })[mode];
  $("medal-status").textContent = status;
  $(regions ? "region-test-sync" : "result-sync").textContent = status;
  $("medal-retry").hidden = mode !== "retry";
  $("medal-stamp").setAttribute("aria-label",label+"メダル");
  $("medal-dialog").setAttribute("aria-busy",String(pendingSave));
}
function setMedalMode(mode) {
  if (!medalResult || medalResult.mode==="saved") return;
  medalResult.mode = mode;
  updateMedal();
}
function diagnostic(event, data = {}) {
  try {
    const rows = load("ui-diagnostics") || [];
    rows.push({at:time(), event, ...data});
    save("ui-diagnostics", rows.slice(-250));
  } catch {}
}
function drawExplore(pref) {
  const item = info(), selected = attempt.view;
  $("pref-name").textContent = `${item.name}（${item.reading}）`;
  $("pref-capital").textContent = `都道府県庁所在地　${item.capital}（${item.capital_reading}）`;
  $("pref-capital").classList.toggle("supplement",selected !== "capital");
  renderFactMap(pref,item,selected);
  const facts = {
    capital: [item.capital+"（"+item.capital_reading+"）", ""],
    land: [item.land+"（"+item.land_reading+"）", item.climate+"。"],
    industry: ["産業・特産品", ""],
    ...Object.fromEntries(STORY_TABS.map(tab=>[tab,[args.tab_labels[tab],""]])),
  };
  const relief = attempt.relief;
  if (selected === "land" && relief?.kind === "river" && item.rivers[relief.index]) {
    const river = item.rivers[relief.index];
    const text = pref.id === "30" && river.name === "紀の川" ?
      "奈良県では吉野川と呼ばれ、和歌山県では紀の川と呼ばれます。和歌山市で紀伊水道に注ぎます。" :
      river.name === item.land ? facts.land[1] : "";
    facts.land = [river.name,text];
  } else if (selected === "land" && relief?.kind === "peak" && item.peaks[relief.index]) {
    const peak = item.peaks[relief.index];
    facts.land = [peak.name, `標高は${peak.height}メートルです。`];
  }
  if (selected === "land" && (!relief || relief.kind === "main") && pref.id === "30") {
    facts.land[1] = "有田川の下流には、日当たりのよい斜面にみかんの段々畑が広がります。";
  }
  const [title, text] = facts[selected];
  let photoName = null;
  if (selected === "land") {
    photoName = relief?.kind === "river" ? item.rivers[relief.index]?.name :
      relief?.kind === "peak" ? item.peaks[relief.index]?.name :
      relief?.kind === "extra" ? levelExtras(item)[relief.index]?.name : item.land;
  }
  const landCards = selected === "land" && !$("land-stories").hidden && $("land-stories").childElementCount > 0;
  showPhoto($("fact-photo"), landCards ? null : item.photos?.[photoName]);
  $("fact-title").textContent = landCards ? "地形" : title;
  $("fact-text").textContent = landCards ? "" : text;
  $("fact-text").hidden = landCards || !text;
  $("explore-fact").hidden = selected === "capital";
  const emblem = item.emblem;
  $("pref-emblem").hidden = selected !== "capital" || !emblem;
  if (emblem && selected === "capital") {
    $("pref-emblem-img").src = emblem.src;
    $("pref-emblem-img").alt = `${item.name}の${emblem.label}`;
    $("pref-emblem-label").textContent = `${item.name}の${emblem.label}（${emblem.reading}）`;
    $("pref-emblem-meaning").textContent = emblem.meaning || "";
    $("pref-emblem-credit").href = emblem.credit_url;
  }
  $("industry-stories").hidden = !isStoryView(selected);
  if (selected !== "land") $("land-stories").hidden = true;
  const tabs = visibleTabs();
  for (const key of ["capital","land",...STORY_TABS]) {
    const control = $("discover-"+key);
    control.hidden = !tabs.includes(key);
    control.setAttribute("aria-pressed", String(selected === key));
    control.querySelector("span").hidden = !didOpen(key);
  }
  const canStart = canStartQuiz();
  $("start-quiz").disabled = !canStart;
  const needed = tabs.filter(key=>key!=="capital");
  const remaining = needed.filter(key=>!didOpen(key)).map(key=>`「${args.tab_labels[key]}」`);
  const guide = $("quiz-unlock-hint");
  const message = canStart ? needed.map(key=>args.tab_labels[key]).join("と")+"を たしかめたよ。" :
    remaining.join("と")+"を ひらいてから クイズへ。";
  if (guide.textContent !== message) guide.textContent = message;
}
// 写真は static/chiri_images.bin にまとめてある。見せる写真の部分だけを Range で取りに行く。
const photoUrls = new Map();
let wholePhotoFile = null;
function photoBinUrl() { return new URL("../../app/static/"+args.photo_bin, location.href).href; }
async function photoBytes([offset,length]) {
  if (wholePhotoFile) return (await wholePhotoFile).slice(offset, offset+length);
  const response = await fetch(photoBinUrl(), {headers:{Range:`bytes=${offset}-${offset+length-1}`}});
  if (response.status === 206) return response.arrayBuffer();
  if (!response.ok) throw new Error("photo "+response.status);
  // The server ignored Range: keep the whole file once and cut each photo from it.
  wholePhotoFile = response.arrayBuffer();
  return (await wholePhotoFile).slice(offset, offset+length);
}
function photoUrl(photo) {
  if (!photo.bin) return Promise.resolve(photo.src);
  const key = photo.bin.join(":");
  if (!photoUrls.has(key)) {
    photoUrls.set(key, photoBytes(photo.bin).then(data => URL.createObjectURL(new Blob([data],{type:"image/jpeg"})))
      .catch(error => { photoUrls.delete(key); diagnostic("photo",{outcome:"error",code:String(error.message).slice(0,40)}); return null; }));
  }
  return photoUrls.get(key);
}
function showPhoto(figure, photo) {
  figure.hidden = !photo;
  if (!photo) return;
  const img = figure.querySelector("img");
  const want = photo.bin ? photo.bin.join(":") : photo.src;
  if (img.dataset.photo !== want) {
    img.dataset.photo = want;
    img.removeAttribute("src");
    photoUrl(photo).then(url => { if (url && img.dataset.photo === want) img.src = url; });
  }
  img.alt = photo.caption;
  figure.querySelector("figcaption span").textContent = photo.caption;
  const credit = figure.querySelector("figcaption a");
  credit.href = photo.page;
  credit.textContent = photo.credit;
}
function photoFigure(photo) {
  const figure = document.createElement("figure");
  figure.className = "feature-photo";
  const img = document.createElement("img");
  img.loading = "lazy";
  const caption = document.createElement("figcaption");
  caption.append(document.createElement("span"), " ", Object.assign(document.createElement("a"), {target:"_blank", rel:"noopener noreferrer"}));
  figure.append(img, caption);
  showPhoto(figure, photo);
  return figure;
}
function renderIndustryStories(pref, stories, active) {
  const cards = $("industry-stories");
  if (cards.dataset.prefecture !== pref.id+":"+attempt.view+":"+(attempt.orderSeed||"")) {
    cards.dataset.prefecture = pref.id+":"+attempt.view+":"+(attempt.orderSeed||"");
    cards.replaceChildren(...stories.map(story => {
      const card = document.createElement("section");
      card.className = "local-story";
      card.dataset.story = story.key;
      const category = document.createElement("p");
      category.className = "story-category";
      category.textContent = story.category;
      const heading = document.createElement("h4");
      const pick = document.createElement("button");
      pick.type = "button";
      pick.className = "story-pick";
      const reading = story.reading && story.reading !== story.name ? `（${story.reading}）` : "";
      pick.textContent = `${story.number}. ${story.name}${reading}`;
      pick.onclick = () => selectMapStory(story.key, false);
      heading.append(pick);
      const pitch = document.createElement("p");
      pitch.textContent = story.intro;
      const source = document.createElement("a");
      source.href = story.source;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      source.textContent = story.source_label;
      const photo = info().photos?.[story.name];
      card.append(category,heading,...(photo ? [photoFigure(photo)] : []),pitch,source);
      return card;
    }));
  }
  for (const card of cards.children) {
    const selected = card.dataset.story === active.key;
    card.classList.toggle("active",selected);
    card.querySelector("button").setAttribute("aria-pressed",String(selected));
  }
}
function openFeature(key) {
  if (attempt.phase !== "explore" || !visibleTabs().includes(key)) return;
  wake();
  if (!didOpen(key)) attempt.actions.push({type:"explore",feature:key,at:time()});
  attempt.view = key;
  attempt.relief = null;
  attempt.mapStory = null;
  attempt.orderSeed = uuid();
  drawExplore(prefectures.get(attempt.pref));
  showMapAndPhoto();
  diagnostic("feature_opened",{feature:key});
  readCurrent();
  persist();
}
function startQuiz() {
  if (!canStartQuiz()) return;
  attempt.phase = "quiz";
  nextQuestion();
}
function nextQuestion() {
  if (!attempt || attempt.phase !== "quiz") return;
  stopQuizListening();
  clearSpokenChoice();
  const total = menuForVersion(attempt.menu, attempt.content_version).planned_question_count;
  if (attempt.questions.length >= total) { finish("completed"); return; }
  const q = quizQuestions()[attempt.questions.length];
  attempt.questions.push({id:q.id, shown:time(), options:shuffled(["0","1","2"])});
  persist();
  showQuestion();
  $("quiz-prompt").focus({preventScroll:true});
  readCurrent();
}
function normalizeQuizSpeech(text) {
  return String(text).normalize("NFKC").toLowerCase()
    .replace(/[ァ-ヶ]/g, letter=>String.fromCharCode(letter.charCodeAt(0)-0x60))
    .replace(/[\s\p{P}\p{S}]/gu,"");
}
function choiceVoiceForms(label) {
  const base = label.replace(/[（(][^）)]+[）)]/g,"");
  const notes = [...label.matchAll(/[（(]([^）)]+)[）)]/g)].flatMap(match=>match[1].split(/[、／/]/u));
  return [base, ...notes, label];
}
const QUIZ_SPELLINGS = {
  "根釧台地": ["こんせん台地", "根釧だいち"],
  "りんご": ["林檎"], "みかん": ["蜜柑"], "カキ": ["牡蠣"], "ふぐ": ["河豚"],
  "ねぎ": ["葱"], "たまねぎ": ["玉ねぎ", "玉葱"], "だいこん": ["大根"],
  "なす": ["茄子"], "のり": ["海苔"], "わかめ": ["若布"], "さつまいも": ["薩摩芋"],
};
function completeSpokenChoice(phrase, choices) {
  const exact = choices.filter(choice => choice.forms.includes(phrase));
  if (exact.length === 1) return {...exact[0], completed:false};
  if (exact.length > 1 || phrase.length < 2) return null;
  const partial = choices.filter(choice => choice.forms.some(form =>
    form.startsWith(phrase) && phrase.length * 2 >= form.length));
  return partial.length === 1 ? {...partial[0], completed:true} : null;
}
function parseQuizSpeech(text, question, recorded, pref) {
  let phrase = normalizeQuizSpeech(text).replace(/です$/u, "");
  const prefix = [pref.name, pref.reading].filter(Boolean).map(normalizeQuizSpeech)
    .flatMap(name=>[name+"は",name+"わ"]).find(name=>phrase.startsWith(name));
  if (prefix) phrase = phrase.slice(prefix.length);
  const choices = recorded.options.map(key=>{
    const index = Number(key);
    const forms = choiceVoiceForms(question.options[index]);
    forms.push(...(QUIZ_SPELLINGS[forms[0]] || []), ...question.readings[index].split("、"));
    if (forms[0] === "根釧台地") {
      const reading = phrase.replace(/^(?:混線|混戦|根釧|こんせん)(?:台地|大地|だいち)$/u, "こんせんだいち");
      if (reading === "こんせんだいち") forms.push(phrase);
    }
    return {key, label:forms[0], forms:forms.map(normalizeQuizSpeech).filter(Boolean)};
  });
  const found = completeSpokenChoice(phrase, choices);
  if (found || question.skill !== "emblem" || phrase.length < 2) return found;
  // 県章の意味は文が長いので、言ったことばを1つの選択肢だけがふくむなら、その選択肢にする。
  const inside = choices.filter(choice => choice.forms.some(form => form.includes(phrase)));
  return inside.length === 1 ? {...inside[0], completed:true} : null;
}
function parseEmblemTestSpeech(text) {
  const phrase = normalizeQuizSpeech(text).replace(/です$/u, "");
  const choices = (regionTest.questions.at(-1)?.choices || []).map(id => {
    const {name, reading} = args.discovery[id];
    const forms = [name, reading];
    if (name !== "北海道") forms.push(name.slice(0, -1), reading.replace(/(?:けん|ふ|と)$/u, ""));
    return {key:id, label:name, forms:forms.map(normalizeQuizSpeech).filter(Boolean)};
  });
  return completeSpokenChoice(phrase, choices);
}
function parseSymbolTestSpeech(text) {
  const phrase = normalizeQuizSpeech(text).replace(/です$/u, "");
  const ids = regionTest.questions.at(-1)?.choices || [];
  return completeSpokenChoice(phrase, ids.map(id => {
    const item = args.symbols[id], label = markPlain(item.name);
    // 「学校」だけでは、小・中学校か高等学校か決められない。
    const forms = [label, item.reading, ...item.forms].filter(form => !(ids.includes("koukou") && ["学校","がっこう"].includes(form)));
    return {key:id, label, forms:forms.map(normalizeQuizSpeech).filter(Boolean)};
  }));
}
function parseRegionTestSpeech(text) {
  if (symbolTest()) return parseSymbolTestSpeech(text);
  if (emblemTest()) return parseEmblemTestSpeech(text);
  const phrase = normalizeQuizSpeech(text).replace(/です$/u, "").replace(/(?:地方|ちほう)$/u, "");
  const choices = Object.entries(AREA_LABELS).map(([key,label]) =>
    ({key,label,forms:[normalizeQuizSpeech(label),REGION_TEST_READINGS[key]]}));
  return completeSpokenChoice(phrase, choices);
}
function voiceControlPrefix() {
  return stage === "region-test" ? "region-test" : "quiz";
}
function highlightSpokenChoice(key) {
  const list = $(stage === "region-test" ? "region-test-choices" : "choices");
  for (const item of list.children) item.classList.toggle("voice-candidate", item.dataset.answerKey === key);
}
function clearSpokenChoice() {
  pendingSpokenChoice = null;
  const prefix = voiceControlPrefix();
  $(prefix+"-voice-answer").hidden = true;
  $(prefix+"-voice-confirm").hidden = true;
  highlightSpokenChoice(null);
}
function showSpokenChoice(transcript, choice, confirmed = false) {
  const output = $(voiceControlPrefix()+"-voice-answer");
  const answerLabel = document.createElement("strong");
  answerLabel.textContent = `${confirmed ? "回答" : "選択肢"}「${choice.label}」`;
  output.replaceChildren(`聞き取り「${transcript.trim()}」 → `, answerLabel);
  output.hidden = false;
}
function confirmSpokenChoice() {
  const pending = pendingSpokenChoice;
  if (!pending || !pending.isCurrentQuestion()) return;
  clearSpokenChoice();
  showSpokenChoice(pending.transcript, pending.choice, true);
  diagnostic("speech_answer",{outcome:"accepted",completed:pending.choice.completed});
  pending.accept(pending.choice.key);
}
function drawQuiz() {
  const question = quizQuestions()[attempt.questions.length-1], recorded = attempt.questions.at(-1);
  const answered = recorded.choice !== undefined;
  const topic = {capital:"県庁所在地", map:"地形", industry:"産業・特産品", coast:"海・島", factory:"工業",
    transport:"交通", nature:"国立公園"}[question.skill];
  // The emblem question is about the mark's meaning, so the heading must not show the prefecture name.
  $("quiz-name").textContent = question.skill === "emblem" ? "県章（マーク）" :
    topic ? `${info().name} ・ ${topic}` : info().name;
  $("quiz-prompt").textContent = question.prompt;
  const image = question.image === "emblem" ? info().emblem : null;
  $("quiz-image").hidden = !image;
  if (image) {
    $("quiz-image").src = image.src;
    $("quiz-image").alt = "都道府県のマーク";
  } else $("quiz-image").removeAttribute("src");
  $("choices").replaceChildren(...recorded.options.map(key => {
    const item = document.createElement("li");
    const label = question.options[Number(key)];
    const split = question.skill === "emblem" && label.match(/^(.+)（([^（）]+)）$/);
    // 県章の意味は文が長いので、よみがなを下の行に小さく出す。
    if (split) item.append(split[1], Object.assign(document.createElement("small"), {className:"choice-reading", textContent:split[2]}));
    else item.textContent = label;
    item.dataset.answerKey = key;
    if (answered && key === question.correct) item.className = "answer";
    if (answered && recorded.choice === key && key !== question.correct) item.className = "incorrect";
    return item;
  }));
  $("quiz-voice").hidden = answered;
  if (!answered) clearSpokenChoice();
  $("quiz-format").textContent = question.skill === "emblem" ? "選んだ答えを言ってね。ことばの一部だけでも答えられるよ。" :
    "選んだ名前を言ってね。「〇〇です」でも答えられるよ。";
  updateQuizMic(QuizRecognition ? "" : "このブラウザーでは音声認識を使えません。音声認識に対応したブラウザーで開いてね。");
  $("quiz-feedback").hidden = !answered;
  if (answered) {
    const correctName = choiceVoiceForms(question.options[Number(question.correct)])[0];
    const result = recorded.choice === question.correct ? "せいかい！" : "答えは" + correctName + "です。";
    $("quiz-feedback").textContent = result + " " + question.explanation;
  }
  $("next").hidden = !answered;
  $("next").textContent = attempt.questions.length === menuForVersion(attempt.menu, attempt.content_version).planned_question_count ? "けっかを 見る" : "つぎの問題";
}
function updateQuizMic(message) {
  const prefix = voiceControlPrefix();
  $(prefix+"-voice-status").textContent = message;
  const mic = $(prefix+"-mic");
  mic.disabled = !QuizRecognition || !!quizListener && !quizListener.started;
  mic.textContent = quizListener?.started ? "聞き取りを終える" :
    quizListener ? "マイクを準備中…" : pendingSpokenChoice ? "🎙 言い直す" : "🎙 声で答える";
}
function stopQuizListening(message = "") {
  if (!quizListener) return;
  const {recognition,timer} = quizListener;
  quizListener = null;
  clearTimeout(timer);
  try { recognition.abort(); } catch {}
  updateQuizMic(message);
}
function listenForQuizAnswer() {
  if (document.hidden || !QuizRecognition) return;
  if (stage === "region-test") {
    const test = regionTest, index = test.index;
    if (test.answer !== null || index >= test.order.length) return;
    listenForSpokenChoice(() => stage === "region-test" && regionTest === test && test.index === index,
      parseRegionTestSpeech, answerRegionTest);
  } else if (stage === "game" && attempt?.phase === "quiz") {
    const recorded = attempt.questions.at(-1);
    if (!recorded || recorded.choice !== undefined) return;
    const question = quizQuestions()[attempt.questions.length-1], pref = info();
    listenForSpokenChoice(() => stage === "game" && attempt?.questions.at(-1) === recorded,
      text => parseQuizSpeech(text,question,recorded,pref), (key, method) => answer(key,recorded,method));
  }
}
function listenForSpokenChoice(isCurrentQuestion, parse, accept) {
  if (quizListener) {
    if (quizListener.started) {
      try { quizListener.recognition.stop(); } catch {}
    }
    return;
  }
  if (stage === "game") drawQuiz();
  clearSpokenChoice();
  cancelSpeech();
  wake();
  let recognition;
  try { recognition = new QuizRecognition(); }
  catch { updateQuizMic("マイクを開けませんでした。もう一度試してね。"); return; }
  recognition.lang = "ja-JP";
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.maxAlternatives = 3;
  const listener = {recognition, started:false};
  quizListener = listener;
  const current = () => quizListener === listener && isCurrentQuestion();
  const retry = (message, code) => {
    if (!current()) return;
    diagnostic("speech_answer",{outcome:"retry",code});
    stopQuizListening(message);
  };
  const tryAgain = "聞き取れなかったよ。もう一度「声で答える」を押してね。";
  recognition.onstart = () => {
    if (!current()) return;
    listener.started = true;
    clearTimeout(listener.timer);
    listener.timer = setTimeout(()=>retry(tryAgain,"timeout"),30000);
    updateQuizMic("聞いています。選んだ名前を言ってね。");
  };
  recognition.onresult = event => {
    if (!current()) return;
    const result = event.results[event.resultIndex ?? 0];
    if (!result?.isFinal || !result[0]?.transcript) return;
    const matches = [];
    for (const alternative of Array.from(result).slice(0, recognition.maxAlternatives)) {
      if (!alternative?.transcript) continue;
      const choice = parse(alternative.transcript);
      if (choice) matches.push({...choice, transcript:alternative.transcript});
    }
    const exact = matches.find(match => !match.completed);
    const first = matches[0];
    const choice = exact || (first && matches.every(match => match.key === first.key) ? first : null);
    if (!choice) {
      if (stage === "game") {
        retry("言い直すか、言った名前をタップしてね。","choice");
        const heard = result[0].transcript;
        const output = $("quiz-voice-answer");
        output.textContent = "聞き取り「" + heard + "」";
        output.hidden = false;
        for (const item of $("choices").children) {
          const button = document.createElement("button");
          button.type = "button";
          button.append(...item.childNodes);
          button.onclick = () => {
            if (isCurrentQuestion()) accept(item.dataset.answerKey, "choice");
          };
          item.replaceChildren(button);
        }
      } else {
        retry("選択肢にある名前を、もう一度言ってね。","choice");
      }
      return;
    }
    stopQuizListening();
    const transcript = choice.transcript;
    pendingSpokenChoice = {transcript, choice, isCurrentQuestion, accept};
    showSpokenChoice(transcript, choice);
    highlightSpokenChoice(choice.key);
    updateQuizMic("");
    const confirm = $(voiceControlPrefix()+"-voice-confirm");
    confirm.hidden = false;
    confirm.focus({preventScroll:true});
  };
  recognition.onerror = event => {
    const denied = ["not-allowed","service-not-allowed"].includes(event.error);
    retry(denied ? "マイクの使用を許可してから、もう一度試してね。" :
      event.error==="audio-capture" ? "マイクが使えるか確かめてから、もう一度試してね。" :
      event.error==="network" ? "音声認識の通信に失敗したよ。もう一度試してね。" : tryAgain,event.error);
  };
  recognition.onend = () => retry(tryAgain,"no-result");
  listener.timer = setTimeout(()=>retry("マイクを準備できなかったよ。もう一度試してね。","start-timeout"),15000);
  updateQuizMic("マイクを準備しています。");
  try { recognition.start(); }
  catch { retry("マイクを開けませんでした。もう一度試してね。","start-error"); }
}
function answer(id, recorded, method = "speech") {
  if (attempt?.phase!=="quiz" || attempt.questions.at(-1)!==recorded ||
      recorded.choice!==undefined || !recorded.options.includes(id)) return;
  wake();
  recorded.choice = id;
  recorded.answered = time();
  recorded.input_method = method;
  try {
    const asked = quizQuestions()[attempt.questions.indexOf(recorded)];
    if (asked?.id) cmRecordResult("quiz-results", asked.id, id === (asked.correct ?? "0"));
  } catch (error) {}
  drawQuiz();
  $("next").focus();
  readCurrent();
  persist();
}
function mapPoint(event) {
  const svg = $("map"), matrix = svg.getScreenCTM();
  return matrix ? new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse()) : null;
}
function targetAt(event) {
  const box = $("map").getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) return null;
  const point = mapPoint(event);
  return point ? [...paths].reverse().find(([,path])=>path.isPointInFill(point))?.[0] || null : null;
}
function moveGhost(event) {
  const point = mapPoint(event);
  if (!point) return;
  const [x,y] = prefectures.get(attempt.pref).anchor;
  $("ghost").setAttribute("transform", `translate(${point.x-x} ${point.y-y})`);
  $("ghost").setAttribute("visibility","visible");
}
function finish(status) {
  stopTime();
  attempt.ended = time();
  attempt.status = status;
  if (status === "completed") {
    const total = menuForVersion(attempt.menu, attempt.content_version).planned_question_count;
    const right = attempt.questions.filter(q=>q.choice === "0").length;
    const item = info();
    $("summary").textContent = `${right === total ? "金" : "銀"}メダル　${item.name}　${right} / ${total}問 正解`;
    medalResult = {id:attempt.id,grade:right===total?"gold":"silver",mode:profile?"saving":"local",info:item};
    $("medal-score").textContent = `${item.name}　${right} / ${total}問 正解`;
    diagnostic("round_finished",{state:"completed"});
  }
  cache.history.push(attempt);
  if (profile) cache.queue.push(attempt);
  attempt = null;
  persist();
  sync();
  directFlush("finish");
  if (status === "completed") {
    display("result");
    updateMedal();
    $("medal-dialog").showModal();
    readCurrent();
  } else showMenu();
}

const piece = $("piece");
piece.addEventListener("click", event => {
  if (event.detail !== 0 || placed()) return;
  armed = !armed;
  drawQuestion();
  if (armed) $("map").focus();
});
piece.addEventListener("pointerdown", event => {
  if (!event.isPrimary || placed()) return;
  wake();
  drag = {id:event.pointerId, x:event.clientX, y:event.clientY, moved:false};
  piece.setPointerCapture(event.pointerId);
});
piece.addEventListener("pointermove", event => {
  if (!drag || event.pointerId !== drag.id) return;
  if (Math.hypot(event.clientX-drag.x,event.clientY-drag.y)>5) drag.moved = true;
  if (drag.moved) moveGhost(event);
});
piece.addEventListener("pointerup", event => {
  if (!drag || event.pointerId !== drag.id) return;
  const moved = drag.moved;
  drag = null;
  $("ghost").setAttribute("visibility","hidden");
  if (moved) put(targetAt(event));
  else {
    armed = !armed;
    drawQuestion();
    if (armed) $("feedback").textContent = "地図で 場所を えらぼう。";
  }
});
piece.addEventListener("pointercancel", () => { drag=null; $("ghost").setAttribute("visibility","hidden"); });
$("map").addEventListener("click", event => { if (armed && !placed()) put(targetAt(event)); });
$("map").addEventListener("keydown", event => {
  if (placed()) return;
  const directions = {ArrowDown:1, ArrowRight:1, ArrowUp:-1, ArrowLeft:-1};
  if (Object.hasOwn(directions, event.key)) {
    event.preventDefault();
    const list = zoomed ? [...paths.keys()].filter(id=>{
      const [x,y]=prefectures.get(id).anchor, b=$("map").viewBox.baseVal;
      return x>=b.x && x<=b.x+b.width && y>=b.y && y<=b.y+b.height;
    }) : [...paths.keys()];
    if (!list.length) return;
    const old = list.indexOf([...paths.keys()][keyboard]);
    const next = old < 0 ? (directions[event.key]>0 ? 0 : list.length-1) : (old+directions[event.key]+list.length)%list.length;
    keyboard = [...paths.keys()].indexOf(list[next]);
    drawQuestion();
  } else if ((event.key==="Enter" || event.key===" ") && keyboard>=0) {
    event.preventDefault();
    put([...paths.keys()][keyboard]);
  }
});
$("hint").onclick = () => {
  if (placed()) return;
  wake();
  current().actions.push({type:"hint",at:time()});
  drawQuestion();
  persist();
};
$("zoom").onclick = () => {
  if (placed()) return;
  wake();
  zoomed = !zoomed;
  attempt.mapZoomed = zoomed;
  if (zoomed) current().actions.push({type:"zoom",at:time()});
  updateMap(); drawQuestion(); persist();
};
$("age").onchange = () => { cache.age = Number($("age").value); persist(); showMenu(); };
$("region-test-start").onclick = () => beginRegionTest("regions");
$("emblem-test-start").onclick = () => beginRegionTest("emblems");
$("symbol-test-start").onclick = () => showSymbolList();
for (const button of document.querySelectorAll(".symbol-list-back")) button.onclick = showMenu;
$("emblem-test-hint").onclick = showEmblemHint;
$("region-test-mic").onclick = listenForQuizAnswer;
$("region-test-voice-confirm").onclick = confirmSpokenChoice;
$("region-test-retry").onclick = () => beginRegionTest(regionTest?.kind || "regions");
$("region-test-next").onclick = nextRegionTestQuestion;
$("region-test-back").onclick = () => {
  stopTime();
  regionTest = null;
  $("emblem-test-meaning").hidden = true;
  showMenu();
  $("region-test-start").focus({preventScroll:true});
};
for (const key of ["capital","land",...STORY_TABS]) $("discover-"+key).onclick = () => openFeature(key);
$("reveal-prefecture").onclick = revealPrefecture;
$("start-quiz").onclick = startQuiz;
$("quiz-mic").onclick = listenForQuizAnswer;
$("quiz-voice-confirm").onclick = confirmSpokenChoice;
$("next").onclick = nextQuestion;
$("quit").onclick = () => {
  stopTime();
  persist();
  showMenu();
  $("region-heading").focus({preventScroll:true});
};
$("resume").onclick = () => {
  if (!attempt || !canOpenCourse(menus.get(attempt.menu))) return;
  showQuestion();
  readCurrent();
};
$("voice-toggle").onchange = () => {
  autoVoice = $("voice-toggle").checked;
  if (autoVoice) { stopQuizListening(); readCurrent(); } else cancelSpeech();
};
$("voice-volume").oninput = () => {
  voiceVolume = Number($("voice-volume").value);
  $("voice-volume-value").textContent = `${voiceVolume}%`;
  if (voiceVolume === 0) cancelSpeech();
};
$("voice-volume").onchange = () => save("voice-volume", voiceVolume);
$("voice-speed").onchange = () => {
  voiceSpeed = Number($("voice-speed").value);
  save("voice-speed", voiceSpeed);
  // 速さを変えたら、今の内容をその速さで読み直す。
  if (autoVoice && voiceVolume) readCurrent();
};
$("medal-retry").onclick = () => { setMedalMode("saving"); sync(); };
$("again").onclick = showMenu;
$("retry").onclick = () => {
  if (profile && hello!=="relink") { if (medalResult) setMedalMode("saving"); sync(); }
  else send("hello");
  updateConnection();
};
$("export").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify({version:args.version,build:args.build,records:load("ui-diagnostics") || []},null,2)],{type:"application/json"}));
  const a = document.createElement("a"); a.href = url; a.download = "geography-ui-network-log.json"; a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
};
function pausePage() {
  stopQuizListening();
  stopTime();
  persist();
  cancelSpeech();
}
document.addEventListener("visibilitychange", () => { if (document.hidden) pausePage(); else wake(); });
window.addEventListener("pagehide", pausePage);
window.addEventListener("message", receive);
new ResizeObserver(() => { post("setFrameHeight",{height:Math.ceil(document.body.getBoundingClientRect().height)+1}); realignMapTop(); }).observe(document.body);
post("componentReady",{apiVersion:1});
</script>
</body>
</html>
'''

HUB_URL = "https://chokomana-hkgx4uyxxezjtr2sj35jwj.streamlit.app/"


def setting(name, fallback=""):
    try:
        return str(st.secrets.get(name, os.environ.get(name, fallback))).strip()
    except FileNotFoundError:
        return os.environ.get(name, fallback)


def https(url):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username


def request(path, body):
    base = setting("SUPABASE_URL").rstrip("/")
    key = setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    req = Request(f"{base}/rest/v1/{path}", json.dumps(body).encode(), headers, method="POST")
    with urlopen(req, timeout=11) as response:
        data = response.read()
        return json.loads(data) if data else None


@st.cache_data(ttl=3600, show_spinner=False)
def publish_catalog(base, catalog_revision):
    rows = list(catalog())
    for start in range(0, len(rows), 200):
        batch = rows[start:start+200]
        result = request("rpc/cm_geography_publish_catalog_v1", {"p_rows": batch})
        if not isinstance(result, dict) or result.get("received") != len(batch):
            raise RuntimeError("missing catalog confirmation")


def database_error(error):
    fields = {"http_status": error.code}
    try:
        problem = json.loads(error.read(8192))
    except (ValueError, OSError):
        return fields, False
    if not isinstance(problem, dict):
        return fields, False
    db_code = problem.get("code")
    if isinstance(db_code, str) and re.fullmatch(r"[A-Z0-9]{5,8}", db_code):
        fields["db_code"] = db_code
    message = problem.get("message")
    for label, description in (
        ("event_write", "geography event write failed"),
        ("medal_write", "geography medal write failed"),
        ("unverified_profile", "unverified profile"),
    ):
        if message == description:
            fields["failure"] = label
            break
    if fields.get("failure") in {"event_write", "medal_write"}:
        try:
            detail = json.loads(problem.get("details") or "{}")
        except (TypeError, ValueError):
            detail = None
        if isinstance(detail, dict):
            for key in ("column", "constraint"):
                value = detail.get(key)
                if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value):
                    fields[key] = value
    return fields, db_code == "42501" and message == "unverified profile"


def process(message, state, configured):
    ident = str(UUID(message["id"]))
    if state.get("ack", {}).get("id") == ident:
        return False
    result = {"id": ident, "status": "retry"}
    stage = "connection"
    try:
        if message["action"] == "hello":
            device = message["device"]
            if not re.fullmatch(r"[0-9a-f]{64}", device):
                raise ValueError("invalid device")
            if not configured:
                result["status"] = "local"
            else:
                proof = hashlib.sha256(("chokomana:geography:" + device).encode()).hexdigest()
                ticket = state.get("ticket")
                data = request("rpc/cm_geography_claim_v1", {
                    "p_device_hash": proof,
                    "p_ticket_hash": hashlib.sha256(ticket.encode()).hexdigest() if ticket else None,
                })
                profile = data.get("profile_id")
                if profile:
                    state["profile"] = str(UUID(profile))
                    state["proof"] = proof
                    state["assignment"] = data.get("assignment")
                    age = data.get("age")
                    state["age"] = age if type(age) is int and 1 <= age <= 100 else None
                    result["status"] = "linked"
                else:
                    state.pop("profile", None)
                    state.pop("proof", None)
                    state.pop("assignment", None)
                    state.pop("age", None)
                    result["status"] = "invalid_ticket" if ticket else "local"
                state.pop("ticket", None)
                if "cm_launch" in st.query_params:
                    del st.query_params["cm_launch"]
        elif message["action"] == "sync":
            profile = state["profile"]
            if profile != message.get("profile"):
                raise PermissionError("invalid owner")
            raw = message["attempt"]
            assignment = None
            if raw.get("assignment"):
                stage = "assignment"
                binding = request("rpc/cm_geography_assignment_v1", {
                    "p_device_hash": state["proof"], "p_profile": profile,
                    "p_plan_item_id": str(UUID(raw["assignment"])),
                })
                assignment = binding or None
            stage = "record_validation"
            events, medal = build_records(raw, profile, assignment)
            stage = "record_save"
            saved = request("rpc/cm_geography_save_v1", {
                "p_device_hash": state["proof"], "p_profile": profile,
                "p_events": events, "p_medal": medal,
            })
            if not saved or saved.get("attempt_id") != raw["id"]:
                raise RuntimeError("missing save confirmation")
            result.update(status="saved", attempt_id=saved["attempt_id"], medal_saved=medal is not None)
        else:
            raise ValueError("invalid action")
    except (ValueError, TypeError, KeyError, PermissionError, IndexError):
        result["status"] = "invalid"
    except HTTPError as error:
        fields, relink = database_error(error)
        result.update(fields)
        logging.getLogger(__name__).warning("Geography %s failed: %s", stage, fields)
        if relink:
            result["status"] = "relink"
    except (OSError, RuntimeError):
        logging.getLogger(__name__).warning("Geography persistence unavailable")
    result["stage"] = stage
    state["ack"] = result
    return True


# ── 読み上げの音声（2026-12-24、ちょこまな共通） ──────────────────────────────
# 端末の合成音声はアプリからイントネーションを指定できず、読みや高低がくずれることがある。
# そこで、読み上げをクラウドの日本語音声（Azure AI Speech。Supabase の Edge Function「chokomana-tts」経由）で行う。
# ・画面側は speechSynthesis.speak / cancel を包むだけなので、各画面の読み上げ処理（カラオケ表示・速度・聞き終わりの判定）はそのまま動く。
# ・一度作った音声は Supabase に保存して使い回す（同じ文は2回目から通信1回・Azure の文字数は増えない）。
# ・音声が取れないとき（未設定・通信失敗）は、これまでどおり端末の音声で読む。
# ・無料枠を使い切ったときは新しい音声を作りに行かず、保存済みの文だけクラウド音声、新しい文は端末の音声で読む（来月に自動で戻る）。
# ・Azure のキーは Supabase 側だけに置く。ここで画面に渡すのは、日替わりの合言葉（キーそのものではない）だけ。
CM_CLOUD_TTS_JS = r"""/* ちょこまな共通：読み上げをクラウドの日本語音声（Azure、Supabase の chokomana-tts 経由）に切り替える。
   既存の speechSynthesis.speak / cancel をそのまま包むので、各アプリの読み上げ処理は変えない。
   音声が取れないとき（未設定・通信失敗）は、これまでどおり端末の音声で読む。
   無料枠を使い切ったとき（limited）は新しい音声を作りに行かず、保存済みの文だけクラウド音声、新しい文は端末の音声で読む。 v2 */
(()=>{
 if(window.cmCloudTts)return;
 const api=window.cmCloudTts={active:false,maxWait:2200,prefetch(){},configure(){}};
 const synth=window.speechSynthesis;
 if(!synth||typeof SpeechSynthesisUtterance==='undefined'||typeof fetch!=='function'||typeof Audio==='undefined')return;
 const proto=Object.getPrototypeOf(synth);
 const native={speak:synth.speak.bind(synth),cancel:synth.cancel.bind(synth),pause:synth.pause.bind(synth),resume:synth.resume.bind(synth)};
 const nativeFlag=name=>{try{return !!Object.getOwnPropertyDescriptor(proto,name).get.call(synth)}catch(e){return false}};
 let cfg=null,info=null,pingAt=0,pinging=null,failures=0,retryAt=0,postAt=0;
 let queue=[],current=null,serial=0,audio=null;
 const clips=new Map();
 const clean=t=>String(t??'').normalize('NFC').replace(/[\u0000-\u001f\u007f]/g,' ').replace(/\s+/g,' ').trim();
 const usable=t=>!!t&&!!info&&t.length<=(info.max||600)&&/[\p{L}\p{N}]/u.test(t);
 const japanese=u=>u.lang?/^ja/i.test(u.lang):/[\u3040-\u30ff\u4e00-\u9fff]/.test(u.text||'');
 const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,Number.isFinite(+v)?+v:1));
 function setActive(){api.active=!!(cfg&&info&&info.enabled&&Date.now()>=retryAt)}
 function ping(force){
  if(!cfg||pinging)return pinging;
  if(!force&&info&&Date.now()-pingAt<(info.enabled?(info.limited?600000:1800000):120000))return null;
  pingAt=Date.now();
  pinging=fetch(cfg.url,{cache:'no-store'}).then(r=>r.ok?r.json():null).then(j=>{if(j&&typeof j.enabled==='boolean'){info=j;setActive()}}).catch(()=>{}).finally(()=>{pinging=null});
  return pinging;
 }
 api.configure=c=>{
  if(!c||typeof c.url!=='string'||typeof c.token!=='string'||!/^(https:\/\/|http:\/\/(127\.0\.0\.1|localhost)[:\/])/.test(c.url))return;
  const changed=!cfg||cfg.url!==c.url;
  cfg={url:c.url,token:c.token};
  if(changed)info=null;
  setActive();ping(changed);
 };
 addEventListener('message',e=>{const d=e.data;if(d&&d.type==='streamlit:render'&&d.args&&d.args.cm_tts)api.configure(d.args.cm_tts)});
 function trouble(status){
  if(status===503){if(info)info.enabled=false;pingAt=Date.now()}
  else if(status===401)retryAt=Date.now()+600000;
  else if(++failures>=3){failures=0;retryAt=Date.now()+120000}
  setActive();
  if(retryAt>Date.now())setTimeout(setActive,retryAt-Date.now()+50);
 }
 async function sha256(text){
  if(!(window.crypto&&crypto.subtle))return null;
  const b=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
  return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('');
 }
 async function download(text){
  try{
   const hash=await sha256(info.voice+'\n'+text).catch(()=>null);
   if(hash&&info.base){
    const r=await fetch(info.base+hash+'.mp3').catch(()=>null);
    if(r&&r.ok){const b=await r.blob();if(b.size>200){failures=0;return URL.createObjectURL(b)}}
   }
   // 無料枠を使い切っている間・混み合っている間は、新しい音声を作りに行かない（待たせずに端末の音声で読む）。
   if(info.limited||Date.now()<postAt)return null;
   const r=await fetch(cfg.url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,token:cfg.token})});
   if(r.status===429){
    const j=await r.json().catch(()=>null);
    if(j&&j.error==='busy')postAt=Date.now()+Math.min(300,Math.max(10,+j.retry||30))*1000;
    else{info.limited=true;pingAt=Date.now()}
    return null;
   }
   if(!r.ok){trouble(r.status);return null}
   const b=await r.blob();
   if(b.size<=200){trouble(0);return null}
   failures=0;return URL.createObjectURL(b);
  }catch(e){trouble(0);return null}
 }
 function load(raw){
  const text=clean(raw);
  if(!api.active||!usable(text))return Promise.resolve(null);
  let p=clips.get(text);
  if(p){clips.delete(text);clips.set(text,p);return p}
  p=download(text).then(url=>{if(!url)clips.delete(text);return url});
  clips.set(text,p);
  if(clips.size>80){const [old,op]=clips.entries().next().value;clips.delete(old);op.then(u=>{if(u&&!(current&&current.url===u))URL.revokeObjectURL(u)})}
  return p;
 }
 api.prefetch=list=>{
  if(!api.active)return;
  (Array.isArray(list)?list:[list]).slice(0,8).forEach(t=>{load(t)});
 };
 function fire(u,type,init){
  let ev=null;
  const base={utterance:u,charIndex:0,charLength:0,elapsedTime:0,name:''};
  try{ev=type==='error'?new SpeechSynthesisErrorEvent('error',{...base,...init}):new SpeechSynthesisEvent(type,{...base,...init})}
  catch(e){
   ev=new Event(type);
   for(const [k,v] of Object.entries({...base,...init}))try{Object.defineProperty(ev,k,{value:v})}catch(x){}
  }
  try{u.dispatchEvent(ev)}catch(e){}
 }
 function stopAudio(){
  if(!audio)return;
  audio.onplaying=audio.onended=audio.onerror=null;
  try{audio.pause()}catch(e){}
  audio.removeAttribute('src');
 }
 function finish(c){
  clearInterval(c.timer);
  if(current===c)current=null;
  pump();
 }
 function useNative(c){
  if(current!==c)return;
  c.native=true;
  let guard=null;
  const done=()=>{clearTimeout(guard);c.u.removeEventListener('end',done);c.u.removeEventListener('error',done);finish(c)};
  c.u.addEventListener('end',done);c.u.addEventListener('error',done);
  guard=setTimeout(done,4000+String(c.u.text||'').length*450);
  try{native.speak(c.u)}catch(e){done()}
 }
 function play(c,url){
  const u=c.u,text=String(u.text||''),a=audio??=new Audio();
  stopAudio();
  c.url=url;
  const rate=clamp(u.rate,.5,3);
  a.preload='auto';a.src=url;
  try{a.preservesPitch=true}catch(e){}
  a.defaultPlaybackRate=rate;a.playbackRate=rate;
  try{a.volume=clamp(u.volume,0,1)}catch(e){}
  let last=-1;
  a.onplaying=()=>{
   if(current!==c||c.started)return;
   c.started=true;c.at=performance.now();
   a.playbackRate=rate;
   fire(u,'start');
   c.timer=setInterval(()=>{
    if(current!==c||!(a.duration>0)||!Number.isFinite(a.duration))return;
    const i=Math.min(text.length-1,Math.floor(text.length*a.currentTime/a.duration));
    if(i>last){last=i;fire(u,'boundary',{charIndex:i,charLength:1,name:'word',elapsedTime:(performance.now()-c.at)/1000})}
   },90);
  };
  a.onended=()=>{
   if(current!==c)return;
   stopAudio();
   fire(u,'end',{charIndex:text.length,elapsedTime:(performance.now()-(c.at||performance.now()))/1000});
   finish(c);
  };
  a.onerror=()=>{
   if(current!==c)return;
   stopAudio();
   if(!c.started){useNative(c);return}
   fire(u,'error',{error:'synthesis-failed'});finish(c);
  };
  try{
   const p=a.play();
   if(p&&p.catch)p.catch(()=>{if(current===c&&!c.started){stopAudio();useNative(c)}});
  }catch(e){stopAudio();useNative(c)}
 }
 function pump(){
  if(current||!queue.length)return;
  const c=current={u:queue.shift(),id:++serial,started:false,native:false,paused:false,timer:null,url:null};
  if(!api.active){useNative(c);return}
  let decided=false;
  const wait=setTimeout(()=>{if(!decided&&current===c){decided=true;useNative(c)}},api.maxWait);
  load(c.u.text).then(url=>{
   if(decided||current!==c)return;
   decided=true;clearTimeout(wait);
   if(url)play(c,url);else useNative(c);
  });
 }
 synth.speak=function(u){
  if(cfg)ping(false);
  if(!(u instanceof SpeechSynthesisUtterance)||!japanese(u)||(!api.active&&!current&&!queue.length))return native.speak(u);
  queue.push(u);
  if(api.active)load(u.text);
  pump();
 };
 synth.cancel=function(){
  const c=current,waiting=queue;
  queue=[];current=null;serial++;
  if(c&&!c.native){
   clearInterval(c.timer);stopAudio();
   setTimeout(()=>fire(c.u,'error',{error:c.started?'interrupted':'canceled'}),0);
  }
  waiting.forEach(u=>setTimeout(()=>fire(u,'error',{error:'canceled'}),0));
  return native.cancel();
 };
 synth.pause=function(){
  if(current&&!current.native&&current.started&&audio&&!audio.paused){current.paused=true;try{audio.pause()}catch(e){}}
  return native.pause();
 };
 synth.resume=function(){
  if(current&&!current.native&&current.paused&&audio){current.paused=false;const p=audio.play();if(p&&p.catch)p.catch(()=>{})}
  return native.resume();
 };
 try{
  Object.defineProperty(synth,'speaking',{configurable:true,get:()=>!!current||nativeFlag('speaking')});
  Object.defineProperty(synth,'pending',{configurable:true,get:()=>queue.length>0||nativeFlag('pending')});
  Object.defineProperty(synth,'paused',{configurable:true,get:()=>!!(current&&current.paused)||nativeFlag('paused')});
 }catch(e){}
})();"""

_CM_TTS_FAILED_AT = [0.0]

@st.cache_data(ttl=3600, show_spinner=False)
def _cm_tts_shared_secret(url, _key):
    import json as _json, urllib.request as _request
    headers = {'apikey': _key, 'Accept': 'application/json'}
    if _key.startswith('eyJ'):
        headers['Authorization'] = 'Bearer ' + _key
    request = _request.Request(url + '/rest/v1/chokomana_tts_config?select=secret&limit=1', headers=headers)
    with _request.urlopen(request, timeout=6) as response:
        rows = _json.loads(response.read().decode('utf-8'))
    return str(rows[0]['secret'])

def cm_tts_config(url, key):
    import hmac as _hmac, hashlib as _hashlib, time as _time
    from datetime import datetime as _dt, timezone as _tz
    url = str(url or '').strip().rstrip('/'); key = str(key or '').strip()
    if not url or not key or _time.time() - _CM_TTS_FAILED_AT[0] < 300:
        return None
    try:
        shared = _cm_tts_shared_secret(url, key)
    except Exception:
        _CM_TTS_FAILED_AT[0] = _time.time()
        return None
    day = _dt.now(_tz.utc).strftime('%Y-%m-%d')
    return {'url': url + '/functions/v1/chokomana-tts',
            'token': _hmac.new(shared.encode(), ('cm-tts:' + day).encode(), _hashlib.sha256).hexdigest()}


# ── 速すぎる回答への注意（2026-12-28、ちょこまな共通） ──────────────────────────────
# 適当に答えている・答えを覚えているだけ、を防ぐため、速すぎる回答をその場で判定して「適当」として扱い、注意を画面と音声で出す（本人への確かめはしない）。
#   ・速すぎる回答＝その単元でふだん正解するときの時間（直近30日の中央値）の半分より短い、最初の回答（正誤は問わない）。
#     みまもりの「適当」と同じ物差し。境目は Supabase の chokomana-haste（cm_haste_limits_v1）が返す。記録が少ない単元では出さない。
#   ・純粋な暗記の単元（Supabase の表 cm_haste_memory_menus）では、速くて正解の回答は対象にしない（速くてまちがいは対象）。
#   ・類題を作れる単元（いまは そろばんの計算チャレンジ）では、速くて正解の回答は類題1問で確かめ、まちがえたときだけ「適当」にする。
#   ・注意は、正誤や解説の読み上げが終わって静かになってから出す。アプリの記録・採点・読み上げの処理は変えない。
#   ・同じ回に2回以上あったら、その回のメダルの色が1段階下がる（データベースの chokomana_medal_before_insert_v2）。
#   ・このブロック（CM_HASTE_JS と cm_haste_config）は全アプリで同じ内容。アプリごとに違うのは CM_HASTE_APP と CM_HASTE_HOOKS だけ。
CM_HASTE_APP = 'geography'
CM_HASTE_JS = r"""/* ちょこまな共通：速すぎる回答へのリアルタイム注意（2026-12-28）。 v5
   速すぎる回答＝その単元でふだん正解するときの時間（直近30日の中央値）の半分より短い、最初の回答（正誤は問わない）。
   境目は Supabase の chokomana-haste（cm_haste_limits_v1）から受け取る。まだ記録が少なく境目がない単元では何も出さない。
   ただし純粋な暗記の単元（保存先の表 cm_haste_memory_menus）では、速くて正解の回答は対象にしない（速くてまちがいは対象）。
   類題を作れる単元（アプリが window.cmHasteCheckMaker を用意している。いまは そろばんの計算チャレンジ）では、速くて正解の回答は
   すぐ「適当」にせず、同じ級の類題を1問出して確かめる。正解なら何も記録しない（その回の同じ単元は以後たずねない）。まちがえたら「適当」にする。
   それ以外の速すぎる回答は、その時点で「適当に答えた」として扱う（本人への確かめはしない）。注意を画面と音声で出し、記録は chokomana-haste に残す。
   同じ回に2回以上あったら、データベース側でその回のメダルの色が1段階下がる。
   各アプリは、記録の共通処理（cmTrackUnitTime）から cmHaste.event(event, owner) を呼ぶ。結果画面のメダルの色は cmHaste.lower(回のID, 色) を通す。
   回答の記録・採点・読み上げの処理そのものは変えない。注意は、アプリの読み上げ（正誤や解説）が終わって静かになってから出す。
   それまでと、注意を出している間は、画面の操作だけを受け付けない（最長30秒で必ず注意を出し、ボタンは必ず使えるようになる）。 */
(()=>{
 if(window.cmHaste)return;
 const api=window.cmHaste={event(){},response(){},configure(){},lower(a,g){return g},medals(){},active:false,get busy(){return !!open}};
 let cfg=null,profile=null,limits=null,limitsAt=0,loading=null;
 const sessions=new Map(),units=new Map(),seen=new Set(),snaps=new Map(),shown=new Map(),passed=new Set(),blocks=[];
 let open=null,waiting=[];
 const synth=window.speechSynthesis||null;
 let lastRate=1,lastVolume=1;
 const media=new Set();

 function call(body){
  if(!cfg||!profile)return Promise.resolve(null);
  return fetch(cfg.url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,token:cfg.token,profile,app:cfg.app}),keepalive:true})
   .then(r=>r.ok?r.json():null).catch(()=>null);
 }
 function loadLimits(force){
  if(!cfg||!profile||loading)return loading;
  if(!force&&limits&&Date.now()-limitsAt<600000)return null;
  if(!force&&!limits&&Date.now()-limitsAt<60000)return null;
  limitsAt=Date.now();
  loading=call({action:'limits'}).then(j=>{if(j&&j.menus&&typeof j.menus==='object'){limits=j;api.active=true}}).finally(()=>{loading=null});
  return loading;
 }
 api.configure=c=>{
  if(!c||typeof c.url!=='string'||typeof c.token!=='string'||typeof c.app!=='string'||!/^(https:\/\/|http:\/\/(127\.0\.0\.1|localhost)[:\/])/.test(c.url))return;
  const changed=!cfg||cfg.url!==c.url||cfg.app!==c.app;
  cfg={url:c.url,token:c.token,app:c.app};
  if(changed){limits=null;limitsAt=0;api.active=false}
  if(typeof c.profile==='string'&&c.profile)learner(c.profile);
  loadLimits(changed);
 };
 // 学習者（連携済みのときだけ分かる）。アプリの Python から届くか、記録の profile_id から分かる。
 function learner(id){
  if(typeof id!=='string'||!id||id===profile)return;
  profile=id;limits=null;limitsAt=0;api.active=false;loadLimits(true);
 }
 addEventListener('message',e=>{const d=e.data;if(d&&d.type==='streamlit:render'&&d.args&&d.args.cm_haste)api.configure(d.args.cm_haste)});

 function limitFor(menu){
  if(!limits)return null;
  const v=menu!=null&&Object.prototype.hasOwnProperty.call(limits.menus,menu)?limits.menus[menu]:limits.app;
  return typeof v==='number'&&v>0?v:null;
 }
 function memorized(menu){
  return menu!=null&&limits&&Array.isArray(limits.memory)&&limits.memory.some(p=>typeof p==='string'&&p&&String(menu).startsWith(p));
 }
 function countKey(attempt){return 'cm_haste_n:'+attempt}
 function warned(attempt){try{return parseInt(sessionStorage.getItem(countKey(attempt))||'0',10)||0}catch(e){return 0}}
 // 結果画面に出すメダルの色：その回の注意が2回以上なら1段階下げた色を返す（何度呼んでも、下げた色を渡しても、1段階だけ）。
 // 実際のメダルの色はデータベースが同じ決まりで決める。検定（合格＝金）には使わない。
 const LOWER={gold:'silver',silver:'bronze',bronze:'white'};
 api.lower=(attempt,grade)=>{
  try{
   if(!attempt||!LOWER[grade]&&grade!=='white')return grade;
   const key='cm_haste_g:'+attempt;let memo=null;
   try{memo=JSON.parse(sessionStorage.getItem(key)||'null')}catch(e){}
   if(memo&&memo.to===grade)return grade;
   if(warned(String(attempt))<2||!LOWER[grade])return grade;
   const to=LOWER[grade];
   try{sessionStorage.setItem(key,JSON.stringify({from:grade,to}))}catch(e){}
   return to;
  }catch(e){return grade}
 };
 // 「適当」として記録する（その回の何回目かを返す）。
 function flag(row){
  const n=bump(row.attempt_id);
  call({action:'warn',...row});
  return n;
 }
 function blockedSince(t0){
  if(!t0)return 0;
  let sum=0;const now=Date.now();
  for(const b of blocks){const s=Math.max(b.s,t0),e=Math.min(b.e||now,now);if(e>s)sum+=e-s}
  return sum;
 }
 function bump(attempt){
  let n=0;
  try{n=parseInt(sessionStorage.getItem(countKey(attempt))||'0',10)||0}catch(e){}
  n++;
  try{sessionStorage.setItem(countKey(attempt),String(n))}catch(e){}
  return n;
 }
 // 共通の記録（session_started / item_presented / response_submitted）を見る。
 api.event=(event,owner)=>{
  try{
   if(!event||typeof event!=='object')return;
   learner(event.profile_id);
   const p=event.payload||{},type=event.event_type;
   if(type==='session_started'){if(event.attempt_id){try{sessionStorage.setItem(planKey(event.attempt_id),p.plan_item_id||'none')}catch(e){}sessions.set(event.attempt_id,p.menu_id??null);if(sessions.size>20)sessions.delete(sessions.keys().next().value)}loadLimits(false);return}
   if(type==='item_presented'){
    if(event.occurrence_id){
     shown.set(event.occurrence_id,Date.now());if(shown.size>200)shown.delete(shown.keys().next().value);
     if(p.unit_menu_id){units.set(event.occurrence_id,p.unit_menu_id);if(units.size>200)units.delete(units.keys().next().value)}
     if(p.question_snapshot&&typeof p.question_snapshot==='object'){snaps.set(event.occurrence_id,p.question_snapshot);if(snaps.size>50)snaps.delete(snaps.keys().next().value)}
    }
    return;
   }
   if(type!=='response_submitted'||p.response_index!==1)return;
   if(p.response_status!=null&&p.response_status!=='answered')return;
   const menu=units.get(event.occurrence_id)??(sessions.has(event.attempt_id)?sessions.get(event.attempt_id):owner&&owner.unitClock?owner.unitClock.menu:null);
   api.response({attempt_id:event.attempt_id,occurrence_id:event.occurrence_id,question_id:event.question_id,menu_id:menu,ms:p.answer_latency_ms,correct:p.is_correct});
  }catch(e){}
 };
 // 1問ぶんの最初の回答を判定する（共通の記録を使わないアプリはここを直接呼ぶ）。
 api.response=r=>{
  try{
   if(!r)return false;
   learner(r.profile_id);
   if(!cfg||!profile||!r.attempt_id||!r.occurrence_id)return false;
   // 注意や確かめを出していた時間は、この問題を考えた時間に入れない。
   const ms=Number(r.ms)-blockedSince(shown.get(r.occurrence_id));
   if(!Number.isFinite(ms)||ms<=0)return false;
   const key=r.attempt_id+'|'+r.occurrence_id;
   if(seen.has(key))return false;
   // 境目をまだ受け取っている途中なら、届いてから一度だけ判定し直す。
   if(!limits){const p=loadLimits(false)||loading;if(p&&!r.cmRetry)p.then(()=>{api.response({...r,cmRetry:true})});return false}
   seen.add(key);if(seen.size>400)seen.delete(seen.values().next().value);
   const limit=limitFor(r.menu_id);
   if(limit===null||ms>=limit)return false;
   // 純粋な暗記の単元（保存先の cm_haste_memory_menus）では、速くて正解の回答は「覚えていて速い」と見て対象にしない。
   if(r.correct===true&&memorized(r.menu_id))return false;
   const row={attempt_id:String(r.attempt_id),occurrence_id:String(r.occurrence_id),question_id:r.question_id!=null?String(r.question_id):null,menu_id:r.menu_id!=null?String(r.menu_id):null,
    latency_ms:Math.round(ms),limit_ms:limit,is_correct:typeof r.correct==='boolean'?r.correct:null};
   // 速くて正解：類題を作れる単元では、類題1問で確かめてから決める。
   if(r.correct===true){
    const trust=row.attempt_id+'|'+row.menu_id;
    if(passed.has(trust))return false;
    let problem=null;
    try{if(typeof window.cmHasteCheckMaker==='function')problem=window.cmHasteCheckMaker(row.menu_id,snaps.get(r.occurrence_id)||null)}catch(e){}
    if(problem&&typeof problem.text==='string'&&problem.text&&Number.isFinite(Number(problem.answer))){show({kind:'check',row,trust,problem:{text:problem.text,answer:Number(problem.answer)}});return true}
   }
   show({kind:'warn',row,n:flag(row)});
   return true;
  }catch(e){return false}
 };

 // ── 読み上げ：アプリの読み上げには手を加えない（速さ・音量を見るだけ）。いま音が出ているかどうかを調べる ──
 if(synth){
  try{
   const speak=synth.speak;
   synth.speak=function(u){
    try{if(u&&typeof u.rate==='number'&&!u.cmHaste){lastRate=u.rate;if(typeof u.volume==='number')lastVolume=u.volume}}catch(e){}
    return speak.apply(this,arguments);
   };
  }catch(e){}
 }
 try{
  const play=HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play=function(){
   try{media.add(this);if(media.size>40)media.delete(media.values().next().value)}catch(e){}
   return play.apply(this,arguments);
  };
 }catch(e){}
 function sounding(){
  try{if(synth&&(synth.speaking||synth.pending))return true}catch(e){}
  for(const el of media){try{if(!el.paused&&!el.ended&&!el.loop&&Number.isFinite(el.duration)&&el.duration<45)return true}catch(e){}}
  return false;
 }

 // ── 画面 ──
 const R=(k,y)=>'<ruby>'+k+'<rt>'+y+'</rt></ruby>';
 const LINES_FIRST=[
  [R('答','こた')+'えるのが '+R('速','はや')+'すぎます。','答えるのが速すぎます。'],
  [R('適当','てきとう')+'に '+R('解','と')+'いては だめですよ。','適当に解いてはだめですよ。'],
  [R('答','こた')+'えを '+R('覚','おぼ')+'えているだけでも だめですよ。','答えを覚えているだけでもだめですよ。'],
  [R('問題','もんだい')+'を よく '+R('読','よ')+'んで、'+R('考','かんが')+'えてから '+R('答','こた')+'えましょう。','問題をよく読んで、考えてから答えましょう。'],
 ];
 const LINE_MEDAL=[R('速','はや')+'すぎる '+R('答','こた')+'えが 2'+R('回','かい')+' ありました。'+R('今回','こんかい')+'の メダルは 1'+R('段階','だんかい')+' '+R('下','さ')+'がります。','速すぎる答えが2回ありました。今回のメダルは1段階下がります。'];
 const LINE_AGAIN=[R('速','はや')+'すぎる '+R('答','こた')+'えが また ありました。','速すぎる答えがまたありました。'];
 const LINE_ASK=[R('今','いま')+'の '+R('答','こた')+'えは、'+R('適当','てきとう')+'に '+R('答','こた')+'えたと '+R('記録','きろく')+'します。','今の答えは、適当に答えたと記録します。'];
 const CSS='#cmHasteBack{position:fixed;inset:0;z-index:2147483600;background:transparent;transition:background .2s}#cmHasteBack.cm-haste-on{background:#1b222a99}'
  +'#cmHasteBox{position:fixed;left:0;right:0;z-index:2147483601;display:flex;align-items:center;justify-content:center;padding:12px;box-sizing:border-box;pointer-events:none}'
  +'#cmHasteCard{pointer-events:auto;width:min(460px,100%);max-height:100%;overflow:hidden;box-sizing:border-box;background:#fffdf5;color:#2b3440;border:3px solid #d9822b;border-radius:16px;padding:16px 16px 14px;box-shadow:0 10px 30px #0005;font-family:system-ui,-apple-system,"Hiragino Sans","Yu Gothic",sans-serif;text-align:center;word-break:keep-all;overflow-wrap:anywhere}'
  +'#cmHasteCard h2{margin:0 0 8px;font-size:21px;line-height:2;color:#b4530c}'
  +'#cmHasteCard p{margin:0;font-size:17px;line-height:2.1;font-weight:600}'
  +'#cmHasteCard p.cm-haste-now{background:#ffe9a8;border-radius:8px}'
  +'#cmHasteCard p.cm-haste-medal{color:#a3261b}'
  +'#cmHasteCard .cm-haste-ask{margin-top:10px;padding-top:8px;border-top:2px dashed #e3c9a4;font-size:18px}'
  +'#cmHasteCard rt{font-size:.5em;font-weight:500}'
  +'#cmHasteBtns{display:flex;gap:10px;margin-top:10px}'
  +'#cmHasteBtns button{flex:1;min-height:56px;border-radius:12px;border:2px solid #315f86;background:#fff;color:#1f4263;font-size:17px;font-weight:700;line-height:1.9;cursor:pointer;font-family:inherit}'
  +'#cmHasteBtns button:disabled{opacity:.45;cursor:default}'
  +'#cmHasteProblem{margin:10px 0 6px;font-size:30px;font-weight:800;line-height:1.5;color:#1f2a36;overflow-wrap:anywhere;word-break:normal}'
  +'#cmHasteAnswer{margin:0 auto 8px;min-height:50px;max-width:260px;border:2px solid #315f86;border-radius:12px;background:#fff;font-size:28px;font-weight:800;line-height:46px;color:#1f2a36}'
  +'#cmHasteAnswer:empty::before{content:"?";color:#b3bac2}'
  +'#cmHasteKeys{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;max-width:300px;margin:0 auto}'
  +'#cmHasteKeys button{min-height:48px;border-radius:10px;border:0;background:#eee8dc;color:#24231f;font-size:21px;font-weight:800;line-height:1.7;cursor:pointer;font-family:inherit;touch-action:manipulation}'
  +'#cmHasteKeys button.cm-haste-go{background:#315f86;color:#fff;font-size:17px}'
  +'#cmHasteKeys button.cm-haste-del{font-size:15px}'
  +'#cmHasteCard p.cm-haste-good{color:#1d6b3a;font-size:20px}'
  +'#cmHasteWait{margin-top:6px;font-size:13px!important;font-weight:500!important;color:#6a7480;line-height:1.9!important}';
 function place(box){
  let top=0,height=window.innerHeight||640;
  try{
   const frame=window.frameElement;
   if(frame&&window.parent&&window.parent!==window){
    const vv=window.parent.visualViewport,vTop=(vv&&vv.offsetTop)||0,vH=(vv&&vv.height)||window.parent.innerHeight;
    const fTop=frame.getBoundingClientRect().top;
    top=Math.max(0,vTop-fTop);
    height=Math.max(200,Math.min(window.innerHeight-top,fTop+window.innerHeight-vTop,vH-Math.max(0,fTop-vTop),vH));
   }
  }catch(e){}
  box.style.top=top+'px';box.style.height=height+'px';
 }
 function show(job){
  if(open){waiting.push(job);return}
  if(!document.getElementById('cmHasteCss')){const st=document.createElement('style');st.id='cmHasteCss';st.textContent=CSS;document.head.appendChild(st)}
  // まず操作だけを止める（見た目は変えない）。アプリの読み上げが終わって静かになったら出す。
  const back=document.createElement('div');back.id='cmHasteBack';
  document.body.append(back);
  const state=open={job,row:job.row,back,box:null,timer:null,done:false,guard:null,at:0,ready:false,since:Date.now(),quiet:0,keys:null,block:{s:Date.now(),e:0}};
  blocks.push(state.block);if(blocks.length>40)blocks.shift();
  const stop=e=>{e.stopPropagation()};
  ['click','pointerdown','pointerup','mousedown','mouseup','touchstart','touchend'].forEach(t=>back.addEventListener(t,stop));
  state.keys=e=>{if(state.box&&state.box.contains(e.target))return;if(e.key==='Tab')return;e.stopPropagation();e.preventDefault()};
  addEventListener('keydown',state.keys,true);
  state.timer=setInterval(()=>{
   if(open!==state){clearInterval(state.timer);return}
   const now=Date.now();
   if(sounding())state.quiet=0;else if(!state.quiet)state.quiet=now;
   if((state.quiet&&now-state.quiet>=1200&&now-state.since>=600)||now-state.since>=30000){clearInterval(state.timer);if(job.kind==='check')check(state);else dialog(state,job.n,false)}
  },150);
 }
 function card(state,titleHtml){
  if(state.box)state.box.remove();
  clearInterval(state.timer);clearTimeout(state.guard);
  const box=state.box=document.createElement('div');box.id='cmHasteBox';
  const el=document.createElement('div');el.id='cmHasteCard';el.setAttribute('role','alertdialog');el.setAttribute('aria-modal','true');el.setAttribute('aria-labelledby','cmHasteTitle');
  const h=document.createElement('h2');h.id='cmHasteTitle';h.innerHTML=titleHtml;el.appendChild(h);
  box.appendChild(el);state.back.classList.add('cm-haste-on');document.body.append(box);
  place(box);
  state.at=Date.now();state.ready=false;
  state.timer=setInterval(()=>place(box),300);
  return {el,h};
 }
 // 文ごとに読み上げ、読んでいる箇所を強調する。最後の文が終わったら done を呼ぶ。
 function say(state,parts,done){
  let spoke=false;
  if(synth&&typeof SpeechSynthesisUtterance!=='undefined'){
   try{
    parts.forEach(([el,text],i)=>{
     const u=new SpeechSynthesisUtterance(text);u.lang='ja-JP';u.rate=Math.min(1.3,Math.max(.7,lastRate||1));u.volume=Math.min(1,Math.max(.3,lastVolume||1));u.cmHaste=true;
     u.onstart=()=>{if(open!==state)return;parts.forEach(([x])=>x.classList.remove('cm-haste-now'));el.classList.add('cm-haste-now')};
     if(i===parts.length-1){u.onend=done;u.onerror=done}
     synth.speak(u);
    });
    spoke=true;
   }catch(e){}
  }
  return spoke;
 }
 // 確かめ（類題1問）。正解なら何も記録せずに閉じる。まちがえたら「適当」として記録し、注意を出す。
 function check(state){
  const job=state.job,{el,h}=card(state,R('確','たし')+'かめ '+R('問題','もんだい'));
  const l1=['とても '+R('速','はや')+'く '+R('正解','せいかい')+'しました。','とても速く正解しました。'];
  const l2=[R('本当','ほんとう')+'に '+R('分','わ')+'かっているか、もう 1'+R('問','もん')+' '+R('確','たし')+'かめます。','本当に分かっているか、もう1問確かめます。'];
  const parts=[];
  [l1,l2].forEach(l=>{const p=document.createElement('p');p.innerHTML=l[0];el.appendChild(p);parts.push([p,l[1]])});
  const prob=document.createElement('div');prob.id='cmHasteProblem';prob.textContent=job.problem.text;el.appendChild(prob);
  const ans=document.createElement('div');ans.id='cmHasteAnswer';ans.setAttribute('aria-live','polite');el.appendChild(ans);
  const keys=document.createElement('div');keys.id='cmHasteKeys';
  let value='',locked=false;
  const press=k=>{
   if(open!==state||locked)return;
   if(k==='del')value=value.slice(0,-1);
   else if(k==='go'){
    if(!value)return;
    locked=true;
    if(Number(value)===job.problem.answer){
     passed.add(job.trust);if(passed.size>100)passed.delete(passed.values().next().value);
     keys.remove();
     const g=document.createElement('p');g.className='cm-haste-good';g.innerHTML=R('正解','せいかい')+'です。よく '+R('考','かんが')+'えて '+R('解','と')+'けています。';el.appendChild(g);
     let closed=false;const fin=()=>{if(closed)return;closed=true;close()};
     const spoke=say(state,[[g,'正解です。よく考えて解けています。']],()=>setTimeout(fin,500));
     state.guard=setTimeout(fin,spoke?6000:1800);
    }else{
     dialog(state,flag(job.row),true);
    }
    return;
   }else if(value.length<9)value=(value==='0'?'':value)+k;
   ans.textContent=value;
  };
  const mk=(label,k,cls)=>{const b=document.createElement('button');b.type='button';b.innerHTML=label;if(cls)b.className=cls;b.onclick=()=>press(k);keys.appendChild(b)};
  ['7','8','9','4','5','6','1','2','3'].forEach(d=>mk(d,d));
  mk('1つ '+R('消','け')+'す','del','cm-haste-del');mk('0','0');mk(R('答','こた')+'える','go','cm-haste-go');
  el.appendChild(keys);
  say(state,parts,()=>{if(open===state)parts.forEach(([x])=>x.classList.remove('cm-haste-now'))});
 }
 function dialog(state,n,failed){
  const {el,h}=card(state,failed?R('確','たし')+'かめ '+R('問題','もんだい')+'を まちがえました。':LINES_FIRST[0][0]);
  const lines=(n>=2?[n===2?LINE_MEDAL:LINE_AGAIN]:[]).concat(failed?[LINES_FIRST[2],LINES_FIRST[3]]:[LINES_FIRST[1],LINES_FIRST[2],LINES_FIRST[3]]);
  const parts=[[h,failed?'確かめ問題をまちがえました。':LINES_FIRST[0][1]]];
  lines.forEach(l=>{const p=document.createElement('p');p.innerHTML=l[0];if(l===LINE_MEDAL)p.className='cm-haste-medal';el.appendChild(p);parts.push([p,l[1]])});
  const ask=document.createElement('p');ask.className='cm-haste-ask';ask.innerHTML=LINE_ASK[0];el.appendChild(ask);parts.push([ask,LINE_ASK[1]]);
  const btns=document.createElement('div');btns.id='cmHasteBtns';
  const b1=document.createElement('button');b1.type='button';b1.innerHTML=R('分','わ')+'かりました';b1.disabled=true;b1.onclick=()=>close();btns.appendChild(b1);
  el.appendChild(btns);
  const wait=document.createElement('p');wait.id='cmHasteWait';wait.innerHTML=R('最後','さいご')+'まで '+R('聞','き')+'いてから '+R('押','お')+'してね。';el.appendChild(wait);
  place(state.box);
  // 最後まで読み終えたら（読み上げが使えないときも4秒たったら）ボタンを使えるようにする。
  const ready=()=>{if(open!==state||state.ready)return;const left=4000-(Date.now()-state.at);if(left>0){clearTimeout(state.guard);state.guard=setTimeout(ready,left);return}state.ready=true;clearTimeout(state.guard);parts.forEach(([x])=>x.classList.remove('cm-haste-now'));b1.disabled=false;wait.hidden=true;try{b1.focus({preventScroll:true})}catch(e){}};
  const spoke=say(state,parts,ready);
  if(!state.ready)state.guard=setTimeout(ready,spoke?22000:4000);
 }
 function close(){
  const state=open;if(!state||state.done)return;state.done=true;
  clearInterval(state.timer);clearTimeout(state.guard);
  removeEventListener('keydown',state.keys,true);
  state.back.remove();if(state.box)state.box.remove();
  state.block.e=Date.now();
  open=null;
  const next=waiting.shift();
  if(next)show(next);
 }
 // ── 金メダルを賭けた回（2026-12-28）──
 // やり切ったときのメダル画面で、もらえた枚数だけメダルを並べる。賭けた回かどうかは保存先（chokomana-haste の bet）に聞く。枚数は、金なら3枚、銀なら2枚、銅・白は1枚（賭けないときと同じ）。
 // 各アプリは、メダルの印（アイコン）を描いたあとに毎回 cmHaste.medals(回のID, 印の要素) を呼ぶ。賭けていない回・読めないときは何も変えない。
 const betCount=new Map(),betAsking=new Map();
 const planKey=a=>'cm_bet_plan:'+a;
 function betPlan(a){try{return sessionStorage.getItem(planKey(a))}catch(e){return null}}
 const BET_CSS='.cm-bet-row{display:flex;justify-content:center;align-items:center;gap:14px;margin:0 auto 8px}.cm-bet-row>*{margin:0!important;flex:none}'
  +'.cm-bet-row.cm-bet-many{gap:8px}.cm-bet-many>*{zoom:.8}.cm-bet-twin{animation:cmBetPop .55s cubic-bezier(.2,1.5,.5,1)}@keyframes cmBetPop{from{transform:scale(0) rotate(-90deg)}to{transform:none}}'
  +'.cm-bet-line{flex-basis:100%;text-align:center;margin:0 0 8px!important;font-size:17px!important;font-weight:800;line-height:2!important;color:#8a5a00}.cm-bet-line rt{font-size:.5em;font-weight:600}.cm-result-medal .cm-bet-row{margin:0}.cm-result-medal .cm-bet-line{order:9;margin:0!important}'
  +'@media(prefers-reduced-motion:reduce){.cm-bet-twin{animation:none}}';
 function clearTwins(icon){
  const row=icon.parentElement;
  if(!row||!row.classList.contains('cm-bet-row'))return;
  if(row.nextElementSibling&&row.nextElementSibling.classList.contains('cm-bet-line'))row.nextElementSibling.remove();
  row.before(icon);row.remove();
 }
 function drawTwins(icon){
  const n=icon.classList.contains('gold')||icon.classList.contains('neba')?3:icon.classList.contains('silver')?2:1;
  if(n<2){clearTwins(icon);return}
  const again=icon.dataset.cmBetDrawn===icon.dataset.cmBet;
  clearTwins(icon);
  if(!document.getElementById('cmBetCss')){const st=document.createElement('style');st.id='cmBetCss';st.textContent=BET_CSS;document.head.appendChild(st)}
  const row=document.createElement('div');row.className='cm-bet-row'+(n>2?' cm-bet-many':'');
  icon.before(row);row.append(icon);
  for(let i=1;i<n;i++){
   const twin=icon.cloneNode(true);twin.removeAttribute('id');twin.querySelectorAll('[id]').forEach(x=>x.removeAttribute('id'));
   twin.setAttribute('aria-hidden','true');if(!again)twin.classList.add('cm-bet-twin');row.append(twin);
  }
  const c=icon.classList,R=(k,y)=>'<ruby>'+k+'<rt>'+y+'</rt></ruby>';
  const name=c.contains('neba')||c.contains('gold')?R('金','きん'):c.contains('silver')?R('銀','ぎん'):c.contains('bronze')?R('銅','どう'):R('白','しろ');
  const line=document.createElement('p');line.className='cm-bet-line';
  line.innerHTML=R('金','きん')+'メダルを '+R('賭けた','かけた')+' ごほうび！<br>'+name+'メダルを '+n+R('枚','まい')+' もらえるよ';
  row.after(line);
  icon.dataset.cmBetDrawn=icon.dataset.cmBet;
 }
 api.medals=(attempt,icon,plan)=>{
  try{
   if(!icon)return;
   const id=attempt?String(attempt):'';
   icon.dataset.cmBet=id;
   if(!id){clearTwins(icon);return}
   if(betCount.has(id)){const n=betCount.get(id);if(n>1)drawTwins(icon);else clearTwins(icon);return}
   clearTwins(icon);
   if(!cfg||!profile)return;
   const known=plan!==undefined?(plan||'none'):betPlan(id);
   if(known==='none')return; // 「今日やること」からの回ではない（賭けられない）
   if(!betAsking.has(id)){
    const ask=()=>call({action:'bet',attempt_id:id,plan_item_id:known||null});
    betAsking.set(id,ask().then(j=>j&&j.medals?j:new Promise(r=>setTimeout(r,2500)).then(ask)).then(j=>{if(j&&j.medals)betCount.set(id,j.medals)}).finally(()=>betAsking.delete(id)));
   }
   betAsking.get(id).then(()=>{if(icon.dataset.cmBet===id&&icon.isConnected&&betCount.get(id)>1)drawTwins(icon)});
  }catch(e){}
 };
})();"""
CM_HASTE_HOOKS = (
    ('  recorded.choice = id;\n  recorded.answered = time();\n  recorded.input_method = method;\n',
     '  recorded.choice = id;\n  recorded.answered = time();\n  recorded.input_method = method;\n  try {\n    const cmAt = attempt.questions.indexOf(recorded), cmAsked = quizQuestions()[cmAt];\n    window.cmHaste && window.cmHaste.response({profile_id:profile, attempt_id:attempt.id, occurrence_id:"quiz-" + cmAt,\n      question_id:cmAsked?.id, menu_id:attempt.menu, ms:Date.parse(recorded.answered) - Date.parse(recorded.shown),\n      correct:cmAsked ? id === (cmAsked.correct ?? "0") : null});\n  } catch (error) {}\n'),
    ('  Object.assign(regionTest.questions.at(-1), {choice:key, answered:time(), input_method:method === "choice" ? "choice" : "speech"});\n',
     '  Object.assign(regionTest.questions.at(-1), {choice:key, answered:time(), input_method:method === "choice" ? "choice" : "speech"});\n  try {\n    const cmLast = regionTest.questions.at(-1), cmMenu = symbolTest() ? symbolMenu() : emblemTest() ? args.emblem_test_menu : args.region_test_menu;\n    window.cmHaste && window.cmHaste.response({profile_id:profile, attempt_id:regionTest.id, occurrence_id:"test-" + regionTest.index,\n      question_id:target, menu_id:typeof cmMenu === "string" ? cmMenu : cmMenu?.menu_id,\n      ms:Date.parse(cmLast.answered) - Date.parse(cmLast.shown), correct:key === target});\n  } catch (error) {}\n'),
    ('  const grade = ["gold","silver","bronze"][questions.length-correct] || "white";\n',
     '  const grade0 = ["gold","silver","bronze"][questions.length-correct] || "white";\n  const grade = window.cmHaste ? window.cmHaste.lower(id, grade0) : grade0;\n'),
    ('    $("summary").textContent = `${right === total ? "金" : "銀"}メダル\u3000${item.name}\u3000${right} / ${total}問 正解`;\n    medalResult = {id:attempt.id,grade:right===total?"gold":"silver",mode:profile?"saving":"local",info:item};\n',
     '    const cmGrade0 = right === total ? "gold" : "silver", cmGrade = window.cmHaste ? window.cmHaste.lower(attempt.id, cmGrade0) : cmGrade0;\n    $("summary").textContent = `${({gold:"金",silver:"銀",bronze:"銅",white:"白"})[cmGrade]}メダル\u3000${item.name}\u3000${right} / ${total}問 正解`;\n    medalResult = {id:attempt.id,grade:cmGrade,mode:profile?"saving":"local",info:item,plan:attempt.assignment||null};\n'),
    ('  $("medal-dialog").setAttribute("aria-busy",String(pendingSave));\n',
     '  $("medal-dialog").setAttribute("aria-busy",String(pendingSave));\n  window.cmHaste?.medals(medalResult.id, $("medal-stamp"), medalResult.plan || null);\n'),
)
def cm_haste_config(url, key, profile=None):
    import hmac as _hmac, hashlib as _hashlib, time as _time
    from datetime import datetime as _dt, timezone as _tz
    url = str(url or '').strip().rstrip('/'); key = str(key or '').strip()
    if not url or not key or _time.time() - _CM_TTS_FAILED_AT[0] < 300:
        return None
    try:
        shared = _cm_tts_shared_secret(url, key)  # 読み上げと同じ共有シークレット（1時間覚えているので通信は増えない）
    except Exception:
        _CM_TTS_FAILED_AT[0] = _time.time()
        return None
    day = _dt.now(_tz.utc).strftime('%Y-%m-%d')
    config = {'url': url + '/functions/v1/chokomana-haste', 'app': CM_HASTE_APP,
              'token': _hmac.new(shared.encode(), ('cm-haste:' + CM_HASTE_APP + ':' + day).encode(), _hashlib.sha256).hexdigest()}
    if profile:
        config['profile'] = str(profile)
    return config
def _cm_haste_frontend(frontend):
    # 読み上げ（クラウド音声）のすぐ後ろに読み込む。
    tail = "nativeFlag('paused')});\n }catch(e){}\n})();"
    assert frontend.count(tail) == 1, "haste anchor"
    frontend = frontend.replace(tail, tail + "\n" + CM_HASTE_JS, 1)
    for old, new in CM_HASTE_HOOKS:
        assert frontend.count(old) == 1, "haste hook: " + old[:60]
        frontend = frontend.replace(old, new, 1)
    return frontend


def _cm_cloud_tts_frontend(frontend, config=None):
    # 画面のどのプログラムよりも先に読み込む（最初の <script> の前に入れる）。
    # config を渡したときは、その場で接続先を教える（部品の引数で受け取れない画面用）。
    extra = ''
    if config:
        import json as _json
        extra = '<script>window.cmCloudTts&&cmCloudTts.configure(' + _json.dumps(config) + ')</script>\n'
    cut = frontend.index('<script>')
    return frontend[:cut] + '<script>' + CM_CLOUD_TTS_JS + '</script>\n' + extra + frontend[cut:]


FRONTEND_HTML = _cm_cloud_tts_frontend(FRONTEND_HTML)
FRONTEND_HTML = _cm_haste_frontend(FRONTEND_HTML)


# ── 親への質問（2026-12-31）：「これ難しい」「これを知りたい」 ─────────────────────────
# ほかの教科のアプリと同じボタン。クイズ・日本列島の種類・県章名人の問題の上に出し、みまもりの「親への質問」に届ける。
# ちりは端末の連携先の表がほかのアプリと別なので、送り先は Supabase の geography-difficult（検査と保存の内容は同じ）。
CM_DIFFICULT_JS = r"""
function cmDifficultWidget(a){
 const API='https://keewulninyoeylgflshb.supabase.co/functions/v1/geography-difficult';
 let owner='',storeKey='',data={pending:[],sent:{}},flight=false,lastProof='',lastOwner='',initializing=false,identityFlight=null,messages=new Map();
 const clean=(v,n)=>String(v??'').slice(0,n),uuid=v=>typeof v==='string'&&/^[a-f0-9-]{36}$/.test(v)?v:null;
 const context=()=>{try{const c=a.context();return c&&c.question_id&&c.menu_id?c:null}catch{return null}};
 const key=c=>[c.attempt_id||'',c.occurrence_id||'',c.menu_id,c.question_id].join('|');
 function save(){localStorage.setItem(storeKey,JSON.stringify(data))}
 function ready(){try{return /^[a-f0-9]{64}$/.test(a.proof()||'')}catch{return false}}
 async function loadIdentity(){if(!ready()){owner='';storeKey='';lastProof='';lastOwner='';return}const proof=a.proof(),profile=String(a.owner()||'pending-device');if(!profile){owner='';storeKey='';return}if(lastProof===proof&&lastOwner===profile)return;owner='';storeKey='';initializing=true;
  try{const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(a.source+':'+profile+':'+proof));if(!ready()||a.proof()!==proof||String(a.owner()||'pending-device')!==profile)return;
   owner=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');storeKey='cm_difficult_v1:'+owner;lastProof=proof;lastOwner=profile;
   try{const old=JSON.parse(localStorage.getItem(storeKey)||'null');data=old&&Array.isArray(old.pending)&&old.sent&&typeof old.sent==='object'?old:{pending:[],sent:{}}}catch{data={pending:[],sent:{}}}
  }finally{initializing=false}
 }
 async function identity(){if(identityFlight)return identityFlight;identityFlight=loadIdentity();try{return await identityFlight}finally{identityFlight=null}}
 async function flush(){if(flight||!owner||!ready()||lastProof!==a.proof()||lastOwner!==String(a.owner()||'pending-device')||!data.pending.length||document.hidden)return;flight=true;const proof=lastProof,profile=lastOwner,own=owner,storage=storeKey,batch=data;
  try{for(const row of [...batch.pending]){if(!ready()||a.proof()!==proof||String(a.owner()||'pending-device')!==profile||owner!==own)break;
    const r=await fetch(API,{method:'POST',headers:{'Content-Type':'application/json','X-CM-Child':proof},body:JSON.stringify({action:'child_difficult',source_app:a.source,...row.body}),signal:AbortSignal.timeout(15000)});const out=await r.json();if(!r.ok||!out.ok){row.error=r.status===401?'連携を確認できません。本体の課題から開き直してね。':(out.error||'つうしんを かくにんしてね。');try{save()}catch{}break}
    batch.pending=batch.pending.filter(x=>x.body.request_id!==row.body.request_id);batch.sent[row.key]=true;
    const keys=Object.keys(batch.sent);for(const k of keys.slice(0,Math.max(0,keys.length-300)))delete batch.sent[k];
    try{localStorage.setItem(storage,JSON.stringify(batch))}catch{}
   }
  }catch{}finally{flight=false;draw()}
 }
 async function report(provided=null,kind=''){await identity();const c=provided||context();if(!c)return;if(!ready()){status('ちょこまな本体から開くと、おうちの人に知らせられるよ。');return}if(!owner){status('連携を確認しています。もういちど押してね。');return}const k=key(c)+(kind?'|'+kind:'');if(data.sent[k]||data.pending.some(x=>x.key===k))return true;
  if(data.pending.length>=200){status('まだ おくれていない おしらせが あるよ。つうしんを かくにんしてね。');return}
  let snapshot;try{snapshot=JSON.parse(JSON.stringify(c.snapshot||{}));if(new TextEncoder().encode(JSON.stringify(snapshot)).length>18000)throw Error()}catch{status('問題の情報を保存できませんでした。');return}
  const body={request_id:crypto.randomUUID(),attempt_id:uuid(c.attempt_id),occurrence_id:uuid(c.occurrence_id),menu_id:clean(c.menu_id,200),question_id:clean(c.question_id,2000),category_label:clean(c.category_label||c.menu_id,200),question_label:clean(c.question_label||c.question_id,4000),snapshot:kind?{...snapshot,cm_kind:kind}:snapshot};
  const row={key:k,body};messages.delete(messageKey());data.pending.push(row);try{save()}catch{data.pending.pop();status('端末に保存できません。保存を許可して、もう一度押してね。');return}draw();await flush();return true;
 }
 function messageKey(){const c=context();return String(a.owner()||'')+':'+(c?key(c):'')}
 function status(text,remember=true){if(remember)messages.set(messageKey(),text);const n=document.querySelector('[data-cm-difficult] [role="status"]');if(n&&n.textContent!==text)n.textContent=text}
 let stableBar=null;
 function draw(){
  const c=context();let host=null,active=!!c;try{active=!!(a.active?a.active():c);host=a.host(c)}catch{}
  if(!active||!host){const removed=!!stableBar?.isConnected;stableBar?.remove();return removed}
  if(!stableBar){
   stableBar=document.createElement('div');stableBar.dataset.cmDifficult='';stableBar.className='cm-difficult-bar';
   const b=document.createElement('button');b.type='button';b.className=a.buttonClass||'';b.innerHTML='これ<ruby>難<rt>むずか</rt></ruby>しい';b.setAttribute('aria-label','この問題が難しいことをおうちの人に知らせる');
   b.onclick=()=>{const selected=context();if(selected)report(selected)};
   const msg=document.createElement('span');msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');const b2=document.createElement('button');b2.type='button';b2.className=a.buttonClass||'';b2.dataset.cmKind='know';b2.innerHTML='これを<ruby>知<rt>し</rt></ruby>りたい';b2.setAttribute('aria-label','この問題のことを知りたいとおうちの人に知らせる');b2.onclick=()=>{const selected=context();if(selected)report(selected,'know')};stableBar.append(b,b2,msg);
  }
  const mounted=stableBar.parentElement!==host;if(mounted)host.prepend(stableBar);
  const k=c?key(c):'';let pending=null,sent=false;
  for(const b of stableBar.querySelectorAll('button')){const kk=k+(b.dataset.cmKind?'|'+b.dataset.cmKind:''),p=owner&&c&&data.pending.find(x=>x.key===kk),s=owner&&c&&data.sent[kk];b.disabled=!c||!!(p||s);const pressed=s||p?'true':'false';if(b.getAttribute('aria-pressed')!==pressed)b.setAttribute('aria-pressed',pressed);if(p&&!pending)pending=p;if(s)sent=true}
  const text=pending?(pending.error||'つながったら 自動で送るよ。'):sent?'おしらせしたよ。':!c?'問題が出たら押せるよ。':(messages.get(messageKey())||'');
  status(text,false);return mounted;
 }
 const style=document.createElement('style');style.textContent=`
 .cm-difficult-bar{box-sizing:border-box!important;display:grid!important;grid-template-columns:max-content max-content minmax(0,1fr)!important;align-items:center!important;gap:8px!important;height:52px!important;min-height:52px!important;max-height:52px!important;margin:4px 0 8px!important;flex-shrink:0!important;overflow:hidden!important;text-align:left!important}
 .cm-difficult-bar>button{box-sizing:border-box!important;width:auto!important;min-width:0!important;max-width:100%!important;height:40px!important;min-height:40px!important;margin:0!important;padding:6px 12px!important;border:1px solid #b7c7c2!important;border-radius:10px!important;background:#f8fbfa!important;color:#28554c!important;font-family:inherit!important;font-size:14px!important;font-weight:600!important;line-height:1.3!important;white-space:nowrap!important;cursor:pointer;flex:none!important;box-shadow:none!important}
 .cm-difficult-bar>button:disabled{opacity:.65;cursor:default}.cm-difficult-bar>button[aria-pressed=true]{border-color:#72a08b!important;background:#edf6f1!important}
 .cm-difficult-bar>[role=status]{box-sizing:border-box!important;display:block!important;min-width:0!important;height:36px!important;max-height:36px!important;margin:0!important;padding:0!important;overflow:auto!important;font:12px/18px sans-serif!important;color:#52645d!important;overflow-wrap:anywhere!important}
 `;document.head.append(style);
 const refresh=()=>draw();document.addEventListener('cm:difficult-render',refresh);
 // Render changes are handled before the browser paints, independent of identity/network timers.
 const observer=new MutationObserver(()=>{if(draw()&&typeof a.resize==='function')a.resize()});
 observer.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden']});
 async function tick(){draw();await identity();draw()}
 setInterval(tick,600);setInterval(flush,10000);window.addEventListener('online',()=>tick().then(flush));document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick().then(flush)});draw();tick().then(flush);return {report,refresh:draw};

}

const CM_LEVEL_TOPICS = {capital:"県庁所在地", emblem:"県章", map:"地形", industry:"産業・特産品", coast:"海・島", factory:"工業", transport:"交通", nature:"国立公園"};
function cmDifficultContext() {
  if (stage === "region-test" && regionTest && $("region-test-score").hidden) {
    const last = regionTest.questions.at(-1), emblems = emblemTest();
    if (!last) return null;
    if (symbolTest()) {
      const item = args.symbols[last.target], id = symbolMenu() + "." + last.target;
      return {attempt_id:regionTest.id, menu_id:symbolMenu(), question_id:id,
        category_label:"社会・地理・地図記号名人", question_label:markPlain(SYMBOL_TEST_PROMPT) + "（" + markPlain(item.name) + "）",
        snapshot:{question:{question_id:id, prompt:markPlain(SYMBOL_TEST_PROMPT), options:last.choices.map(key => markPlain(args.symbols[key].name)),
          answer:markPlain(item.name), explanation:markPlain(item.origin)}}};
    }
    const menu = emblems ? args.emblem_test_menu : args.region_test_menu, pref = args.discovery[last.target];
    return {attempt_id:regionTest.id, menu_id:menu, question_id:menu + "." + last.target,
      category_label:"社会・地理・" + (emblems ? "県章名人" : "日本列島の種類"), question_label:emblems ? EMBLEM_TEST_PROMPT : REGION_TEST_PROMPT,
      snapshot:{question:{question_id:menu + "." + last.target, prompt:emblems ? EMBLEM_TEST_PROMPT : REGION_TEST_PROMPT,
        options:emblems ? last.choices.map(id => args.discovery[id].name) : Object.values(AREA_LABELS),
        answer:emblems ? pref.name : AREA_LABELS[last.target], explanation:emblems ? pref.emblem.meaning : null}}};
  }
  if (stage !== "game" || attempt?.phase !== "quiz" || !attempt.questions.length) return null;
  const q = quizQuestions()[attempt.questions.length - 1], menu = menuForVersion(attempt.menu, attempt.content_version);
  if (!q) return null;
  return {attempt_id:attempt.id, menu_id:attempt.menu, question_id:q.id,
    category_label:"社会・地理・" + [info().name, CM_LEVEL_TOPICS[q.skill], levelInfo(menuLevel(menu)).label].filter(Boolean).join("・"),
    question_label:q.prompt, snapshot:{prefecture_id:attempt.pref, content_version:attempt.content_version,
      question:{question_id:q.id, prompt:q.prompt, options:q.options, answer:q.options[Number(q.correct)], explanation:q.explanation}}};
}
const cmGeographyDifficult = cmDifficultWidget({source:"geography", owner:() => profile, proof:() => profile ? device : "",
  active:() => !window.CM_PREVIEW && (stage === "region-test" ? !!regionTest : stage === "game" && attempt?.phase === "quiz"),
  host:() => stage === "region-test" ? $("region-test") : $("phase-quiz"), context:cmDifficultContext});
"""
# 読み上げの間（先へ進めないとき）も、このボタンは押せるようにする。
CM_DIFFICULT_CSS = 'body.speech-locked #game .cm-difficult-bar,body.speech-locked #region-test .cm-difficult-bar{pointer-events:auto}body.speech-locked #game .cm-difficult-bar button,body.speech-locked #region-test .cm-difficult-bar button{opacity:1}.cm-difficult-bar rt{font-size:.55em}'

# 親への質問：親と一緒に問題を開いたときの「説明」と金メダル（ほかの教科のアプリと同じもの）。
CM_PARENT_QUESTION_JS = r"""<script>
(function(){
 if(!window.CM_PREVIEW||window.cmParentQuestion)return;
 const API='https://keewulninyoeylgflshb.supabase.co/functions/v1/chokomana-parent-question';
 const S={};
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const ruby=s=>esc(s).replace(/\{([^|{}]+)\|([^{}]+)\}/g,'<ruby>$1<rt>$2</rt></ruby>');
 const plain=s=>String(s??'').replace(/\{([^|{}]+)\|[^{}]+\}/g,'$1');
 async function call(body,ms){
  const r=await fetch(API,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(ms)});
  const out=await r.json().catch(()=>({}));if(!r.ok||!out.ok)throw Error(out.error||'');return out}
 function say(text){try{const u=new SpeechSynthesisUtterance(plain(text));u.lang='ja-JP';speechSynthesis.cancel();speechSynthesis.speak(u)}catch(e){}}
 function quiet(){try{speechSynthesis.cancel()}catch(e){}}
 let styled=false;
 function css(){if(styled)return;styled=true;const st=document.createElement('style');st.textContent=
  'html.cm-pq-active .cm-preview-end{display:none!important}'+
  'html.cm-pq-active #cmPqIntro#cmPqIntro{display:block!important}'+
  '#cmPqIntro{box-sizing:border-box;max-width:640px;margin:12px auto;padding:16px 14px;border:2px solid #e2c56d;border-radius:16px;background:#fffdf4;color:#24231f;text-align:center;font-family:inherit}'+
  '#cmPqIntro h2{margin:0 0 8px;font-size:22px;line-height:2}'+
  '#cmPqIntro rt,#cmPqMedals rt{font-size:.5em}'+
  '#cmPqIntro .cm-pq-label{margin:0 0 8px;padding:8px 10px;border-radius:10px;background:#f3efe2;font-size:15px;line-height:1.6;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere}'+
  '#cmPqIntro .cm-pq-sub{margin:0 0 10px;font-size:15px;line-height:2}'+
  '#cmPqIntro .cm-pq-state{min-height:34px;margin:6px 0;font-size:17px;font-weight:700;line-height:2;color:#2f6c5c}'+
  '#cmPqIntro .cm-pq-said{margin:8px 0;padding:8px 10px;border:1px solid #cfd9d5;border-radius:10px;background:#fff;text-align:left}'+
  '#cmPqIntro .cm-pq-said small{display:block;font-size:12px;color:#52645d;line-height:2}'+
  '#cmPqIntro .cm-pq-said p{margin:0;font-size:18px;line-height:2;overflow-wrap:anywhere}'+
  '#cmPqIntro .cm-pq-actions{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin:10px 0 6px}'+
  '#cmPqIntro .cm-pq-btn{box-sizing:border-box;min-height:54px;padding:8px 18px;border:2px solid #2f6c5c;border-radius:14px;background:#fff;color:#2f6c5c;font-family:inherit;font-size:18px;font-weight:700;line-height:1.8;cursor:pointer}'+
  '#cmPqIntro .cm-pq-btn.primary{background:#2f6c5c;color:#fff}'+
  '#cmPqIntro .cm-pq-skip{margin-top:6px;padding:6px 10px;border:0;background:none;color:#6b6b6b;font-family:inherit;font-size:13px;line-height:2;text-decoration:underline;cursor:pointer}'+
  '#cmPqMedals{margin:14px auto 4px;text-align:center}'+
  '#cmPqMedals .cm-pq-get{margin:0 0 8px;font-size:22px;font-weight:700;line-height:2;color:#8a5a00}'+
  '#cmPqMedals .cm-pq-row{display:flex;gap:18px;justify-content:center;flex-wrap:wrap}'+
  '#cmPqMedals figure{margin:0;width:132px}'+
  '#cmPqMedals .cm-pq-medal{display:flex;flex-direction:column;align-items:center;justify-content:center;width:92px;height:92px;margin:0 auto 4px;border-radius:50%;border:4px solid #b98900;background:radial-gradient(circle at 32% 28%,#fff6c2,#f2c230 58%,#c8930a);box-shadow:0 2px 6px rgba(0,0,0,.25);color:#5b3d00}'+
  '#cmPqMedals .cm-pq-medal ruby{font-size:40px;font-weight:700;line-height:1.1}'+
  '#cmPqMedals .cm-pq-medal rt{font-size:12px;font-weight:400}'+
  '#cmPqMedals figcaption{font-size:14px;line-height:2;color:#24231f}';
  document.head.append(st)}
 const toB64=blob=>new Promise((ok,ng)=>{const f=new FileReader();f.onload=()=>ok(String(f.result).split(',')[1]||'');f.onerror=()=>ng(Error());f.readAsDataURL(blob)});

 // 問題を出す前に、説明を聞く。終わったら（説明しないで進むときも）start() を1回だけ呼ぶ。
 async function before(id,start,opts){
  opts=opts||{};const s=S[id]||(S[id]={});
  const fit=()=>{try{opts.resize&&opts.resize()}catch(e){}try{window.dispatchEvent(new Event('resize'))}catch(e){}};
  let box=null,done=false,current=null;
  const go=()=>{if(done)return;done=true;if(current)current.cancel();quiet();if(box)box.remove();document.documentElement.classList.remove('cm-pq-active');fit();start()};
  if(!s.info){try{s.info=await call({action:'start',id},12000)}catch(e){s.info=null}}
  // 親への質問ではない・通信できない・「説」をもう持っている → そのまま問題へ。
  if(!s.info||!s.info.question||(s.info.medals&&s.info.medals.explain)||s.token)return go();
  css();
  const know=s.info.kind==='know';
  const Q=know?'この{問題|もんだい}で、{何|なに}を{知|し}りたい？':'この{問題|もんだい}は、どこが{難|むずか}しかった？';
  box=document.createElement('section');box.id='cmPqIntro';box.dataset.cmText='off';
  box.innerHTML='<h2>'+ruby(Q)+'</h2><p class="cm-pq-label"></p>'+
   '<p class="cm-pq-sub">'+ruby('{声|こえ}で{教|おし}えてね。うまく{説明|せつめい}できたら、{金|きん}メダルを1つもらえるよ。')+'</p>'+
   '<div class="cm-pq-state" role="status" aria-live="polite"></div><div class="cm-pq-said" hidden></div><div class="cm-pq-actions"></div>'+
   '<button type="button" class="cm-pq-skip">'+ruby('{説明|せつめい}しないで{問題|もんだい}へ')+'</button>';
  box.querySelector('.cm-pq-label').textContent=String(s.info.label||'');
  box.querySelector('.cm-pq-skip').onclick=go;
  try{(opts.mount||(c=>document.body.prepend(c)))(box)}catch(e){document.body.prepend(box)}
  document.documentElement.classList.add('cm-pq-active');
  const state=box.querySelector('.cm-pq-state'),said=box.querySelector('.cm-pq-said'),actions=box.querySelector('.cm-pq-actions');
  const button=(text,fn,cls)=>{const b=document.createElement('button');b.type='button';b.className='cm-pq-btn'+(cls?' '+cls:'');b.innerHTML=ruby(text);b.onclick=fn;return b};
  const show=(lines,buttons)=>{state.innerHTML=[].concat(lines).filter(Boolean).map(ruby).join('<br>');actions.replaceChildren(...buttons);fit()};
  const talk=()=>button('🎤 {話|はな}す',record,'primary'),again=()=>button('🎤 もう{一度|いちど}{話|はな}す',record,'primary'),next=cls=>button('{問題|もんだい}へ{進|すす}む',go,cls);
  const idle=()=>show('',[talk(),button('🔊 もう{一度|いちど}{聞|き}く',()=>say(Q))]);

  async function judge(blob){
   show('{考|かんが}えているよ…（{声|こえ}を{文字|もじ}にしているよ）',[]);
   let out;
   try{out=await call({action:'judge',id,audio:await toB64(blob),mime:blob.type||''},70000)}
   catch(e){if(done)return;return show(e&&e.message?e.message:'うまく{聞|き}き{取|と}れなかったよ。もう{一度|いちど}{話|はな}してね。',[again(),next()])}
   if(done)return;
   if(!out.heard)return show('{声|こえ}が{聞|き}こえなかったよ。もう{一度|いちど}{話|はな}してね。',[again(),next()]);
   said.hidden=false;said.innerHTML='<small>'+ruby('きみの{説明|せつめい}')+'</small><p>'+ruby(out.transcript||'')+'</p>';
   if(out.explained){
    s.token=out.token||null;say((out.reply||'')+'　よく説明できたね。');
    show(['⭕ '+(out.reply||'よく{説明|せつめい}できたね！'),'{問題|もんだい}が{終|お}わったら「{説|せつ}」の{金|きん}メダルをもらえるよ。'],[next('primary')]);
   }else{
    say(out.reply||'もう少しくわしく教えてね。');
    show([out.reply||'もう{少|すこ}しくわしく{教|おし}えてね。'],[again(),next()]);
   }
  }

  async function record(){
   if(current)return;quiet();
   const MR=window.MediaRecorder;
   if(!MR||!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia)return show('この{画面|がめん}ではマイクを{使|つか}えないよ。',[next('primary')]);
   let stream;
   // マイクの音声処理（エコー除去・雑音除去・自動音量調整）は使わない（ほかの録音と同じ設定）。
   try{stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}})}
   catch(e){return show('マイクを{使|つか}えなかったよ。マイクを{許可|きょか}してから、もう{一度|いちど}{押|お}してね。',[talk(),next()])}
   if(done){stream.getTracks().forEach(t=>t.stop());return}
   const type=['audio/webm;codecs=opus','audio/webm','audio/mp4','audio/ogg;codecs=opus'].find(t=>{try{return MR.isTypeSupported(t)}catch(e){return false}})||'';
   let rec;
   try{rec=new MR(stream,type?{mimeType:type,audioBitsPerSecond:32000}:undefined)}
   catch(e){stream.getTracks().forEach(t=>t.stop());return show('{録音|ろくおん}を{始|はじ}められなかったよ。',[talk(),next()])}
   const chunks=[];let voiced=false,ended=false,cancelled=false,ctx=null,frame=0,timer=0;
   const stop=manual=>{if(ended)return;ended=true;if(manual)voiced=true;clearTimeout(timer);cancelAnimationFrame(frame);try{rec.stop()}catch(e){}};
   rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data)};
   rec.onstop=()=>{stream.getTracks().forEach(t=>t.stop());try{ctx&&ctx.close()}catch(e){}current=null;
    if(cancelled||done)return;
    if(!voiced||!chunks.length)return show('{声|こえ}が{聞|き}こえなかったよ。もう{一度|いちど}{話|はな}してね。',[again(),next()]);
    judge(new Blob(chunks,{type:rec.mimeType||type||'audio/webm'}))};
   // 話し終わったら自動で止める：声が出たあと、静かな時間が1.8秒つづいたら終わり。
   try{
    ctx=new (window.AudioContext||window.webkitAudioContext)();
    const an=ctx.createAnalyser();an.fftSize=1024;ctx.createMediaStreamSource(stream).connect(an);
    const buf=new Float32Array(an.fftSize);let floor=0,n=0,quietAt=0;const t0=performance.now();
    const tick=()=>{if(ended)return;an.getFloatTimeDomainData(buf);let sum=0;for(let i=0;i<buf.length;i++)sum+=buf[i]*buf[i];
     const rms=Math.sqrt(sum/buf.length),now=performance.now();
     if(now-t0<400){floor=(floor*n+rms)/(n+1);n++}
     else if(rms>Math.max(.006,floor*3)){voiced=true;quietAt=0}
     else if(voiced){quietAt=quietAt||now;if(now-quietAt>1800)return stop(false)}
     else if(now-t0>10000)return stop(false);
     frame=requestAnimationFrame(tick)};
    tick();
   }catch(e){voiced=true}
   try{rec.start()}catch(e){stream.getTracks().forEach(t=>t.stop());try{ctx&&ctx.close()}catch(e2){}return show('{録音|ろくおん}を{始|はじ}められなかったよ。',[talk(),next()])}
   timer=setTimeout(()=>stop(false),25000);
   current={cancel(){cancelled=true;stop(false)}};
   show(['{聞|き}いているよ…','{話|はな}し{終|お}わると、{自動|じどう}で{止|と}まるよ。'],[button('{話|はな}し{終|お}わった',()=>stop(true),'primary')]);
  }
  idle();say(Q);
 }

 // 問題が終わったとき：金メダルをわたして、終わりの画面（.cm-preview-end）に見せる。
 async function after(id,opts){
  opts=opts||{};const s=S[id]||(S[id]={});
  if(s.info&&!s.info.question)return;
  const draw=()=>{const host=document.querySelector('.cm-preview-end');if(!host||!s.result)return;
   const old=host.querySelector('#cmPqMedals');if(old)old.remove();
   const got=s.result.awarded||[];if(!got.length)return;css();
   const d=document.createElement('div');d.id='cmPqMedals';d.dataset.cmText='off';
   d.innerHTML='<p class="cm-pq-get">'+ruby('{金|きん}メダルを '+got.length+'つ ゲット！')+'</p><div class="cm-pq-row">'+
    got.map(m=>'<figure><span class="cm-pq-medal"><ruby>'+esc(m.char)+'<rt>'+esc(m.reading)+'</rt></ruby></span><figcaption>'+
     ruby(m.key==='explain'?'うまく{説明|せつめい}できた':'{親|おや}に{質問|しつもん}できた')+'</figcaption></figure>').join('')+'</div>';
   host.append(d);try{opts.resize&&opts.resize()}catch(e){}try{window.dispatchEvent(new Event('resize'))}catch(e){}};
  if(s.result)return draw();
  if(s.finishing)return;s.finishing=true;
  try{s.result=await call({action:'finish',id,token:s.token||null},15000)}catch(e){s.finishing=false;return}
  if((s.result.awarded||[]).length)say('金メダルを'+s.result.awarded.length+'つゲット！');
  draw();
 }
 window.cmParentQuestion={before,after};
})();
</script>"""

CM_PREVIEW_HEAD_JS = r"""<script>
// 確認モード（みまもりの「むずかしい」から開いたとき）。この画面では端末にも記録を残さない。
(function(){const re=/[?&]cm_preview=[0-9a-fA-F-]{36}(?:&|#|$)/;let on=false;try{on=re.test(window.parent.location.search)}catch(e){}try{on=on||re.test(document.referrer||'')}catch(e){}
 window.CM_PREVIEW=on;if(!on)return;
 function mem(){const m=new Map();return{get length(){return m.size},key(i){return Array.from(m.keys())[i]??null},getItem(k){k=String(k);return m.has(k)?m.get(k):null},setItem(k,v){m.set(String(k),String(v))},removeItem(k){m.delete(String(k))},clear(){m.clear()}}}
 const ls=mem(),ss=mem();
 try{Object.defineProperty(window,'localStorage',{value:ls,configurable:true});Object.defineProperty(window,'sessionStorage',{value:ss,configurable:true});Object.defineProperty(window,'indexedDB',{value:undefined,configurable:true})}catch(e){}
 window.CM_PREVIEW_SAFE=window.localStorage===ls;
})();
</script>"""

GEOGRAPHY_PREVIEW_JS = r"""<style>.cm-preview-banner{position:sticky;top:0;z-index:1300;background:#fff1c9;color:#6b4b00;border-bottom:1px solid #e2c56d;padding:6px 12px;font-size:14px;font-weight:700;text-align:center}.cm-preview-banner rt,.cm-preview-end rt{font-size:.55em}.cm-preview .sync,.cm-preview #menu,.cm-preview #quit,.cm-preview #region-test-back,.cm-preview #course,.cm-preview #count,.cm-preview #region-test-count{display:none!important}.cm-preview.cm-pq-active #game,.cm-preview.cm-pq-active #region-test{display:none!important}.cm-preview-end{text-align:center;padding:24px 8px}.cm-preview-end h2{line-height:2.1}</style>
<script>
(function(){
 if(!window.CM_PREVIEW)return;
 document.documentElement.classList.add('cm-preview');
 let item=null,state='';
 const ruby=s=>String(s).replace(/\{([^|{}]+)\|([^{}]+)\}/g,'<ruby>$1<rt>$2</rt></ruby>');
 const banner=document.createElement('div');banner.className='cm-preview-banner';banner.setAttribute('role','status');
 banner.innerHTML=ruby('{確認|かくにん}モード：この{問題|もんだい}は{記録|きろく}されません');document.body.prepend(banner);
 const end=document.createElement('section');end.className='cm-preview-end';end.hidden=true;banner.after(end);
 function panel(text,retry){for(const name of ['game','region-test','result'])$(name).hidden=true;end.hidden=false;
  end.innerHTML='<h2>'+ruby(text)+'</h2>'+(retry?'<button type="button">'+ruby('もう{一度|いちど} この{問題|もんだい}')+'</button>':'');
  const b=end.querySelector('button');if(b)b.onclick=()=>{state='';run()}}
 // 記録・送信をしない。
 persist=function(){};sync=function(){};directFlush=async function(){};
 function done(ok){state='done';stopTime();cancelSpeech();panel((ok?'{正解|せいかい}！':'{残念|ざんねん}…')+'<br>{確認|かくにん}が{終|お}わりました（{記録|きろく}はされていません）。',true);
  attempt=null;regionTest=null;window.cmParentQuestion?.after(item.id)}
 function open(){
  const id=item.question_id,tests=[[args.region_test_menu,'regions'],[args.emblem_test_menu,'emblems'],...[1,2,3,4].map(level=>[args.symbol_test_menus[level],'symbols',level])].find(([menu])=>id.startsWith(menu+'.'));
  end.hidden=true;
  if(tests){const key=id.slice(tests[0].length+1);if(tests[1]==='symbols'?!args.symbols[key]:tests[1]==='emblems'?!args.discovery[key]?.emblem:!AREA_LABELS[key])return false;
   const areas=[...menus.values()].filter(menu=>menu.region!=='all').flatMap(courseAreas);
   const target=tests[1]!=='regions'?{key}:areas.find(area=>area.key===key);if(!target)return false;
   const first=drawRegionTestQuestion;
   drawRegionTestQuestion=function(){drawRegionTestQuestion=first;regionTest.order=[target];first()};
   beginRegionTest(tests[1],tests[2]||1);return true}
  const pref=Object.keys(args.discovery).find(key=>{const d=args.discovery[key];return d.level_pool.some(q=>(q.ref||q.id)===id)});
  if(!pref)return false;
  const own=menus.get(item.menu_id),menu=own&&own.prefectures.includes(pref)?own:[...menus.values()].filter(m=>m.prefectures.includes(pref)).sort((x,y)=>menuLevel(y)-menuLevel(x))[0];
  attempt={id:uuid(),menu:menu.menu_id,pref,started:time(),content_version:args.version,area:null,phase:'quiz',actions:[],intervals:[],questions:[],quiz_ids:[id],assignment:null};
  if(!quizQuestions()[0]){attempt=null;return false}
  nextQuestion();return true}
 function run(){
  if(state||!item)return;
  if(!window.CM_PREVIEW_SAFE)return panel('この{画面|がめん}では{確認|かくにん}モードを{使|つか}えません。',false);
  state='intro';
  const go=()=>{state='open';if(!item.found||!open()){state='none';panel('この{問題|もんだい}は{見|み}つかりませんでした。',false)}};
  if(!item.found||!window.cmParentQuestion)return go();
  cmParentQuestion.before(item.id,go,{mount:c=>banner.after(c)})}
 // 1問で終わる。
 $('next').onclick=()=>{const q=quizQuestions()[0];done(attempt.questions.at(-1).choice===(q.correct??'0'))};
 $('region-test-next').onclick=()=>done(regionTest.answer===regionTest.order[0].key);
 const label=()=>{for(const id of ['next','region-test-next'])if($(id).textContent!=='おわる')$(id).textContent='おわる'};
 new MutationObserver(label).observe($('game'),{childList:true,subtree:true});new MutationObserver(label).observe($('region-test'),{childList:true,subtree:true});label();
 addEventListener('message',event=>{if(event.source!==parent||event.data?.type!=='streamlit:render')return;
  const next=event.data.args?.preview_question;if(next&&item?.id!==next.id){item=next;state=''}setTimeout(run,0)});
})();
</script>"""


def _geography_question_frontend(frontend):
    """「これ難しい」「これを知りたい」と、みまもりから開いた1問を記録せずに解く確認モードを加える。"""
    for old, new in (
        ('<meta charset="utf-8">', '<meta charset="utf-8">' + CM_PREVIEW_HEAD_JS + CM_PARENT_QUESTION_JS),
        ('</style></head>', CM_DIFFICULT_CSS + '</style></head>'),
        ('post("componentReady",{apiVersion:1});\n', CM_DIFFICULT_JS + 'post("componentReady",{apiVersion:1});\n'),
    ):
        assert frontend.count(old) == 1, 'parent question anchor: ' + old[:40]
        frontend = frontend.replace(old, new, 1)
    end = frontend.rindex('</body>')
    return frontend[:end] + GEOGRAPHY_PREVIEW_JS + frontend[end:]


FRONTEND_HTML = _geography_question_frontend(FRONTEND_HTML)


def _cm_publish_page(frontend, folder, static_args=None):
    """画面を folder に書き出す。変わらない大きな部分は別ファイルにして、ブラウザに覚えさせる（2026-12-22）。

    index.html は Streamlit がキャッシュさせないので、中のプログラムは中身から名前を付けた .js に分ける。
    static_args（教材など、いつも同じ引数）は、再描画のたびに送り直さず、画面側で受け取った引数に足す。
    辞書どうしで名前が重なる引数は、毎回送る中身のほうを優先して1段だけ合わせる。
    """
    folder = Path(folder)
    retry = ("onerror=\"try{const k='cm_asset_retry',t=Date.now();if(t-(+sessionStorage.getItem(k)||0)>20000)"
             "{sessionStorage.setItem(k,t);location.reload()}}catch(e){}\"")

    def script(name, content):
        raw = content.encode('utf-8')
        target = folder / f"{name}-{hashlib.sha256(raw).hexdigest()[:16]}.js"
        if not target.exists() or target.stat().st_size != len(raw):
            part = target.with_name(target.name + '.' + os.urandom(4).hex())
            part.write_bytes(raw)
            part.replace(target)
        return f'<script charset="utf-8" src="{target.name}" {retry}></script>'

    parts, position, first = [], 0, None
    while (start := frontend.find('<script', position)) >= 0:
        opened = frontend.index('>', start) + 1
        closed = frontend.index('</script>', opened)
        if first is None:
            first = len(parts) + 1
        parts.append(frontend[position:start])
        body = frontend[opened:closed]
        end = closed + len('</script>')
        plain = frontend[start:opened] == '<script>' and len(body) > 50000
        parts.append(script('app', body) if plain else frontend[start:end])
        position = end
    parts.append(frontend[position:])
    if static_args:
        text = json.dumps(static_args, ensure_ascii=False, separators=(',', ':'))
        for before, after in (('\\', '\\\\'), ("'", "\\'"), ('\u2028', '\\u2028'), ('\u2029', '\\u2029')):
            text = text.replace(before, after)
        # いちばん先に登録するので、画面のプログラムが受け取る前に足し終わる。毎回新しい写しを渡す。
        parts.insert(first, script('static', "(()=>{const text='" + text + """';
addEventListener('message',event=>{
 if(event.source!==parent||event.data?.type!=='streamlit:render'||!event.data.args)return;
 const args=event.data.args,fixed=JSON.parse(text),plain=v=>v&&typeof v==='object'&&!Array.isArray(v);
 for(const key in fixed)args[key]=plain(fixed[key])&&plain(args[key])?{...fixed[key],...args[key]}:fixed[key];
});
})();"""))
    part = folder / ('index.html.' + os.urandom(4).hex())
    part.write_text(''.join(parts), encoding='utf-8')
    part.replace(folder / 'index.html')


# いつも同じ引数（地図・県の教材・単元の一覧。約2.2MB）。画面側に1回だけ渡し、再描画のたびには送らない。
def static_component_args():
    return dict(map=MAP, discovery=DISCOVERY, menus=list(LEVEL_MENUS.values()),
        version=LEVEL_VERSION, quiz4_version=VERSION, quiz4_menus=list(MENUS.values()),
        levels=[dict(level=level, key=key, label=label, count=count) for level, key, label, count in LEVELS],
        tab_labels=TAB_LABELS, photo_bin=PHOTO_BIN_NAME, previous_version=TWO_QUESTION_VERSION, previous_menus=list(TWO_QUESTION_MENUS.values()),
        quiz_skills=list(QUIZ_SKILLS), legacy_version=THREE_QUESTION_VERSION,
        legacy_menus=list(THREE_QUESTION_MENUS.values()), legacy_quiz_skills=list(THREE_QUESTION_SKILLS),
        region_test_menu=REGION_TEST_MENU, region_test_version=REGION_TEST_VERSION,
        emblem_test_menu=EMBLEM_TEST_MENU, emblem_test_version=EMBLEM_TEST_VERSION, emblem_test_count=EMBLEM_TEST_COUNT,
        symbols=symbol_component_data(), symbol_extras=SYMBOL_EXTRAS, symbol_groups=[list(group) for group in SYMBOL_GROUPS], symbol_test_menu=SYMBOL_TEST_MENU, symbol_test_version=SYMBOL_TEST_VERSION,
        symbol_test_menus={str(level): menu for level, menu in SYMBOL_TEST_MENUS.items()}, symbol_level_labels=SYMBOL_LEVEL_LABELS,
        symbol_menus=list(SYMBOL_MENUS.values()),
        symbol_test_count=SYMBOL_TEST_COUNT)


@st.cache_resource(show_spinner=False)
def frontend_folder(page, build):
    folder = TemporaryDirectory(prefix="chokomana_geography_")
    _cm_publish_page(page, folder.name, static_component_args())
    return folder


@st.cache_resource(max_entries=1, show_spinner=False)
def frontend_build(page):
    static = json.dumps(static_component_args(), ensure_ascii=False)
    return hashlib.sha256((page + static).encode("utf-8")).hexdigest()[:16]


def cm_graduation_snapshot(rows, profile, source):
    if not isinstance(rows, list) or len(rows) > 1:
        raise ValueError('invalid graduation state')
    if not rows:
        return {}
    row = rows[0]
    if str(row.get('profile_id')) != str(profile) or row.get('source_app') != source:
        raise ValueError('graduation owner mismatch')
    items = row.get('items')
    if not isinstance(items, dict):
        raise ValueError('invalid graduation items')
    return {key: item for key, item in items.items()
            if key.startswith(('unit:', 'question:', 'unlock:')) and isinstance(item, dict)}


def cm_poll_graduation(st, state, profile, source, read_rows):
    # The profile comes from the server-verified link, never the browser message.
    if state.get('_cm_graduation_owner') != profile:
        state['_cm_graduation_owner'] = profile
        state['_cm_graduation_units'] = []
        state['_cm_unlock_units'] = []
        state.pop('_cm_graduation_checked', None)
    if not profile:
        return
    import time
    if time.monotonic() - state.get('_cm_graduation_checked', -15) < 14:
        return
    state['_cm_graduation_checked'] = time.monotonic()
    try:
        items = cm_graduation_snapshot(read_rows(), profile, source)
    except Exception as exc:
        import logging
        logging.getLogger('chokomana_graduation').warning('%s graduation read failed (%s)', source, type(exc).__name__)
        return
    units = sorted(key[5:] for key, item in items.items()
                   if key.startswith('unit:') and isinstance(item.get('record'), dict))
    # 集約アプリが「進む条件」を満たした単元の次の級に付ける鍵の解除（一度開いたら開いたまま）。
    unlocked = sorted(key[7:] for key, item in items.items()
                      if key.startswith('unlock:') and isinstance(item.get('record'), dict))
    if units != state['_cm_graduation_units'] or unlocked != state.get('_cm_unlock_units', []):
        state['_cm_graduation_units'] = units
        state['_cm_unlock_units'] = unlocked
        st.rerun()


def cm_geography_graduation_rows(profile):
    base = setting('SUPABASE_URL').rstrip('/')
    key = setting('SUPABASE_SERVICE_ROLE_KEY') or setting('SUPABASE_SECRET_KEY')
    params = urlencode({'profile_id': 'eq.' + profile, 'source_app': 'eq.geography',
                        'select': 'profile_id,source_app,items', 'limit': '1'})
    headers = {'apikey': key}
    if not key.startswith('sb_secret_'):
        headers['Authorization'] = 'Bearer ' + key
    with urlopen(Request(base + '/rest/v1/chokomana_graduation_states?' + params, headers=headers), timeout=8) as response:
        return json.load(response)


def hub_return_url():
    hub = setting("CHOKOMANA_HOME_URL", HUB_URL)
    parts = urlsplit(hub if https(hub) else HUB_URL)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if key != "cm_plan_return"]
    query.append(("cm_plan_return", "1"))
    return urlunsplit(parts._replace(query=urlencode(query)))


def cm_preview_row(raw, configured):
    """みまもりの「親への質問」から ?cm_preview=<その記録のID> で開かれたときの問題。"""
    raw = str(raw or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", raw):
        return None
    cached = st.session_state.get("cm_preview_row")
    if isinstance(cached, dict) and cached.get("id") == raw:
        return cached
    row = {"id": raw, "found": False}
    if not configured:
        return row
    key = setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY")
    headers = {"apikey": key}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + key
    params = urlencode({"id": "eq." + raw, "source_app": "eq." + SOURCE, "select": "question_id,menu_id", "limit": "1"})
    try:
        with urlopen(Request(setting("SUPABASE_URL").rstrip("/") + "/rest/v1/cm_watch_difficulties?" + params, headers=headers), timeout=8) as response:
            data = json.load(response)
    except (OSError, ValueError):
        return row
    if data:
        row.update(question_id=data[0]["question_id"], menu_id=data[0]["menu_id"], found=True)
    st.session_state["cm_preview_row"] = row
    return row


def main():
    st.set_page_config(page_title="ちょこまな｜しゃかい・ちり", page_icon="🗾", layout="wide",
                       initial_sidebar_state="collapsed")
    st.markdown("<style>.block-container{max-width:1050px;padding:1.4rem .8rem}"
                "header[data-testid='stHeader']{background:transparent}</style>", unsafe_allow_html=True)
    state = st.session_state.setdefault("geography", {})
    ticket = st.query_params.get("cm_launch")
    hub_speed = st.query_params.get("cm_speech_speed")
    if ticket and re.fullmatch(r"[A-Za-z0-9_-]{20,128}", ticket):
        mark = hashlib.sha256(ticket.encode()).hexdigest()
        if mark != state.get("launch"):
            state.clear()
            state.update(ticket=ticket, launch=mark)
    if hub_speed in ("0", "1", "2", "3", "4"):
        state["hub_speech_speed"] = int(hub_speed)
    base = setting("SUPABASE_URL")
    configured = https(base) and bool(setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY"))
    preview = cm_preview_row(st.query_params.get("cm_preview"), configured)
    if preview:
        # 確認モード：学習者の確認・記録の保存を行わず、1問だけ解く。画面からの保存の依頼は受け付けない。
        build = frontend_build(FRONTEND_HTML)
        component = declare_component(f"chokomana_geography_{build}", path=frontend_folder(FRONTEND_HTML, build).name)
        component(graduated_units=[], unlocked_units=[], build=build, age=None, go_top=0, hub_speech_speed=None,
                  cm_tts=cm_tts_config(base, setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY")) if configured else None,
                  cm_haste=None, configured=False, profile=None, commit_url=None, plan_launch=False, assignment=None, ack=None,
                  catalog_status=None, preview_question=preview, key="geography_preview", default=None)
        return
    if configured and state.get("catalog_checked") != CATALOG_REVISION:
        state["catalog_checked"] = CATALOG_REVISION
        start = perf_counter()
        outcome, fields = "saved", {}
        try:
            publish_catalog(base, CATALOG_REVISION)
        except HTTPError as error:
            fields, _ = database_error(error)
            outcome = "retry"
        except (ValueError, OSError, RuntimeError):
            outcome = "retry"
        state["catalog_status"] = dict(operation="catalog", stage="catalog", outcome=outcome,
                                       code=fields.pop("http_status", None),
                                       ms=round((perf_counter()-start)*1000), **fields)
    back_col, top_col, _ = st.columns([1.3, 1.3, 5], gap="small")
    with back_col:
        st.link_button("← ちょこまなへ", hub_return_url(), use_container_width=True)
    with top_col:
        # Tells the map app to return to its course menu; the current attempt stays resumable.
        if st.button("⌂ トップに戻る", key="geography_go_top", use_container_width=True):
            state["go_top"] = state.get("go_top", 0) + 1
    build = frontend_build(FRONTEND_HTML)
    component = declare_component(f"chokomana_geography_{build}", path=frontend_folder(FRONTEND_HTML, build).name)
    profile = state.get('profile') if configured else None
    @st.fragment(run_every=15)
    def check_graduation():
        cm_poll_graduation(st, state, profile, 'geography', lambda: cm_geography_graduation_rows(profile))
    check_graduation()
    message = component(graduated_units=state.get('_cm_graduation_units', []), unlocked_units=state.get('_cm_unlock_units', []),
        build=build, age=state.get("age"), go_top=state.get("go_top", 0), hub_speech_speed=state.get("hub_speech_speed"),
        cm_tts=cm_tts_config(setting("SUPABASE_URL"), setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY")) if configured else None,
        cm_haste=cm_haste_config(setting("SUPABASE_URL"), setting("SUPABASE_SERVICE_ROLE_KEY") or setting("SUPABASE_SECRET_KEY"), profile) if configured else None,
        configured=configured, profile=state.get("profile"),
        commit_url=(base.rstrip("/") + "/functions/v1/geography-learning-commit") if configured else None,
        plan_launch=bool(state.get("launch")), assignment=state.get("assignment"), ack=state.get("ack"), catalog_status=state.get("catalog_status"),
        key="geography_" + state.get("launch", "standalone")[:16], default=None)
    if isinstance(message, dict):
        try:
            if process(message, state, configured):
                st.rerun()
        except (ValueError, KeyError, TypeError):
            return


if __name__ == "__main__":
    main()
