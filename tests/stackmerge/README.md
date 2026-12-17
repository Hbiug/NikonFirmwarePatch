# Pixel shift / stack merge: host tests

Host builds of the `z8merge/src` engine (no camera, no emulator). No Nikon file is needed: `mk_synthetic_nef.py`
writes a Z8-style NEF container and `host_job fill` encodes a 14-bit lossless test strip into it.

```sh
SRC=../../z8merge/src
gcc -O2 -g -w -I$SRC -o hj host_job.c -lm
python3 mk_synthetic_nef.py src.NEF && ./hj . fill src.NEF
mkdir -p root/A/DCIM/100NCZ_8 root/B/DCIM/101NCZ_8
./hj root make $PWD/src.NEF A/DCIM/100NCZ_8 1 5 2000 11 1      # 5 noisy frames, consecutive shutter counts
./hj root make $PWD/src.NEF B/DCIM/101NCZ_8 100 20 7000 21 1   # 20 frames on card B
for i in 1 2 3 4; do python3 mk_synthetic_nef.py root/A/DCIM/100NCZ_8/DSC_006$i.NEF $i 5000 100 61 && ./hj root fill root/A/DCIM/100NCZ_8/DSC_006$i.NEF; done   # a 4-shot pixel-shift group
./hj root list                     # every group: shift / mean / median rows
./hj root run                      # "select all": pixel-shift groups + mean rows (the pixel-shift merge needs the AArch64 AF kernel: run it without that group on x86)
./hj root runmed                   # every median row
./hj root check    root/A/DCIM/100NCZ_8/DSC_0001_AVG.NEF root/A/DCIM/100NCZ_8/DSC_000[1-5].NEF   # expect 0 differing samples
./hj root checkmed root/A/DCIM/100NCZ_8/DSC_0001_MED.NEF root/A/DCIM/100NCZ_8/DSC_000[1-5].NEF
./hj root cycle                    # the RAMP row's OK cycle, targets with their ramp, job refusals
./hj root runramp down             # every RAMP row with that ramp (up / down / both)
./hj root checkramp down root/A/DCIM/100NCZ_8/DSC_0001_RDN.NEF root/A/DCIM/100NCZ_8/DSC_000[1-5].NEF
```

`H_ALLOC_LIMIT=<bytes>` limits the host heap to exercise smaller bands. `roundtrip.c` checks that decoding a real
firmware-written NEF and re-encoding it gives the original strip byte for byte (needs a camera NEF).
