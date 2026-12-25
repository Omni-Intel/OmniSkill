// Offline OCR of a single user-selected screenshot. Never print OCR content.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <ImageIO/ImageIO.h>
int main(int argc, const char *argv[]) { @autoreleasepool {
    if(argc!=2)return 2;
    NSURL *url=[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
    CGImageSourceRef src=CGImageSourceCreateWithURL((__bridge CFURLRef)url,NULL);
    if(!src)return 3;
    NSDictionary *opts=@{(__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways:@YES,
        (__bridge NSString *)kCGImageSourceCreateThumbnailWithTransform:@YES,
        (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize:@2400};
    CGImageRef image=CGImageSourceCreateThumbnailAtIndex(src,0,(__bridge CFDictionaryRef)opts);
    CFRelease(src);
    if(!image)return 4;
    VNRecognizeTextRequest *req=[VNRecognizeTextRequest new];
    req.recognitionLevel=VNRequestTextRecognitionLevelAccurate;
    req.recognitionLanguages=@[@"zh-Hans",@"en-US"];
    req.usesLanguageCorrection=NO;
    VNImageRequestHandler *handler=[[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
    CGImageRelease(image);
    if(![handler performRequests:@[req] error:NULL])return 5;
    NSMutableSet *hits=[NSMutableSet set];
    NSDictionary *terms=@{@"missing":@[@"未找到设备",@"设备断开",@"disconnected",@"no device found"],
       @"contact":@[@"接触不良",@"阻抗过高",@"poor contact",@"high impedance"],
       @"noise":@[@"信号干扰",@"噪声过大",@"excessive noise"]};
    for(VNRecognizedTextObservation *row in req.results){
        VNRecognizedText *t=[row topCandidates:1].firstObject;
        if(t.confidence<0.5)continue;
        NSString *line=t.string.lowercaseString;
        for(NSString *key in terms)for(NSString *word in terms[key])
            if([line containsString:word])[hits addObject:key];
    }
    puts(hits.count==1?[[hits anyObject] UTF8String]:"unknown");
    return 0;
}}
