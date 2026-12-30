# TensorRT 视觉实验资源

仅[学习计划](../docs/Jetson端侧推理学习计划.md)第 5 周需要。按下表在本目录准备文件，再将整个目录复制到开发板。第三方模型、标签和照片保留在本机，请遵循对应来源的使用条款。

|相对路径|获取方式|
|---|---|
|models/mobilenetv2-12.onnx|[ONNX Model Zoo 的 MobileNet V2](https://github.com/onnx/models/blob/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx)|
|labels/imagenet.txt|[PyTorch Hub 类别表](https://github.com/pytorch/hub/blob/master/imagenet_classes.txt)，保存后改名|
|images/dog.jpg|[PyTorch Hub 样图](https://github.com/pytorch/hub/blob/master/images/dog.jpg)或自备分类照片|
|models/yolox_nano.onnx|选做，从 [YOLOX ONNXRuntime 示例](https://github.com/Megvii-BaseDetection/YOLOX/tree/main/demo/ONNXRuntime) 选择 Nano|
|images/street.jpg|选做，自备可用于检测的街景照片|

原实验使用的两个模型可在 Linux 下执行 `sha256sum models/*.onnx` 比对。

```text
c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5  models/mobilenetv2-12.onnx
c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d  models/yolox_nano.onnx
```
