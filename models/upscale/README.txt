Drop your upscaling / super-resolution ONNX model file(s) here (*.onnx).

The app does NOT ship, download, or train any upscaling model - it only
scans this folder and lists whatever .onnx files it finds in the "Upscale"
tab's model dropdown. Most anime-friendly super-resolution models (e.g.
Real-ESRGAN / ESRGAN anime exports, waifu2x ONNX exports, etc.) that take a
single RGB image tensor in and return a larger RGB image tensor out should
work out of the box. Click "Refresh" in the Upscale tab after adding files
here.
