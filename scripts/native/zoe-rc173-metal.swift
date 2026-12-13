import Foundation
import Metal
import CoreGraphics
import ImageIO

struct Vertex { var position: SIMD2<Float>; var uv: SIMD2<Float> }
struct Art { let width: Int; let height: Int; let bytes: [UInt8] }
struct Result: Codable {
    let device: String, layer: String, frames: Int, exactFrames: Int
    let differingPixels: Int, comparedPixels: Int, maxChannelDelta: Int
    let triangles: Int, textureUploads: Int, vertexBuffers: Int, indexBuffers: Int
    let medianWallMS: Double, medianGPUms: Double?, gpuTimingSamples: Int
}
enum ReviewError: Error { case failed(String) }
func require<T>(_ value: T?, _ message: String) throws -> T {
    guard let value else { throw ReviewError.failed(message) }; return value
}
func load(_ path: String) throws -> Art {
    let source = try require(CGImageSourceCreateWithURL(URL(fileURLWithPath:path) as CFURL,nil),"image_source")
    let image = try require(CGImageSourceCreateImageAtIndex(source,0,nil),"image_decode")
    let w=image.width,h=image.height
    var bytes=[UInt8](repeating:0,count:w*h*4)
    try bytes.withUnsafeMutableBytes { p in
        let ctx = try require(CGContext(data:p.baseAddress,width:w,height:h,bitsPerComponent:8,bytesPerRow:w*4,space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue),"bitmap")
        ctx.draw(image,in:CGRect(x:0,y:0,width:w,height:h))
    }
    return Art(width:w,height:h,bytes:bytes)
}
let shader = """
#include <metal_stdlib>
using namespace metal;
struct V { float2 position; float2 uv; };
struct Out { float4 position [[position]]; float2 uv; };
vertex Out vs(uint i [[vertex_id]], const device V *v [[buffer(0)]]) {
  Out o; o.position=float4(v[i].position,0,1); o.uv=v[i].uv; return o;
}
fragment float4 fs(Out in [[stage_in]],texture2d<float> art [[texture(0)]]) {
  uint2 p=uint2(clamp(floor(in.uv),float2(0),float2(art.get_width()-1,art.get_height()-1)));
  return art.read(p);
}
"""
func run(_ device: MTLDevice,_ art: Art,_ label: String) throws -> Result {
    let W=512,H=512,n=8
    let queue=try require(device.makeCommandQueue(),"queue")
    let lib=try device.makeLibrary(source:shader,options:nil)
    let pipelineDesc=MTLRenderPipelineDescriptor()
    pipelineDesc.vertexFunction=lib.makeFunction(name:"vs");pipelineDesc.fragmentFunction=lib.makeFunction(name:"fs")
    pipelineDesc.colorAttachments[0].pixelFormat = .rgba8Unorm
    let pipeline=try device.makeRenderPipelineState(descriptor:pipelineDesc)
    let texDesc=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:art.width,height:art.height,mipmapped:false)
    texDesc.usage = .shaderRead;texDesc.storageMode = .managed
    let tex=try require(device.makeTexture(descriptor:texDesc),"source_texture")
    art.bytes.withUnsafeBytes { tex.replace(region:MTLRegionMake2D(0,0,art.width,art.height),mipmapLevel:0,withBytes:$0.baseAddress!,bytesPerRow:art.width*4) }
    let outDesc=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:W,height:H,mipmapped:false)
    outDesc.usage = .renderTarget;outDesc.storageMode = .managed
    let out=try require(device.makeTexture(descriptor:outDesc),"target_texture")
    var indices=[UInt16]()
    for j in 0..<n { for i in 0..<n { let a=UInt16(j*(n+1)+i),b=a+1,c=a+UInt16(n+1),d=c+1;indices += [a,b,d,a,d,c] } }
    let ib=try require(indices.withUnsafeBytes { device.makeBuffer(bytes:$0.baseAddress!,length:$0.count,options:.storageModeShared) },"indices")
    let vb=try require(device.makeBuffer(length:(n+1)*(n+1)*MemoryLayout<Vertex>.stride,options:.storageModeShared),"vertices")
    let ptr=vb.contents().bindMemory(to:Vertex.self,capacity:(n+1)*(n+1))
    var exact=0,changed=0,maxDelta=0,wall=[Double](),gpu=[Double]()
    // Four translated quads, then four affine shears; original texels and alpha retained.
    for frame in 0..<8 {
        let ox=Double(32+frame*3),oy=Double(24+frame*2),shear=frame<4 ? 0.0 : (frame%2==0 ? 0.25 : -0.125)
        for j in 0...n { for i in 0...n {
            let u=Double(i*art.width)/Double(n),v=Double(j*art.height)/Double(n)
            let x=ox+u+shear*v,y=oy+v
            ptr[j*(n+1)+i]=Vertex(position:SIMD2(Float(2*x/Double(W)-1),Float(1-2*y/Double(H))),uv:SIMD2(Float(u),Float(v)))
        }}
        let start=DispatchTime.now().uptimeNanoseconds
        let cmd=try require(queue.makeCommandBuffer(),"command")
        let pass=MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture=out;pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store;pass.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,0)
        let enc=try require(cmd.makeRenderCommandEncoder(descriptor:pass),"render_encoder")
        enc.setRenderPipelineState(pipeline);enc.setVertexBuffer(vb,offset:0,index:0);enc.setFragmentTexture(tex,index:0)
        enc.drawIndexedPrimitives(type:.triangle,indexCount:indices.count,indexType:.uint16,indexBuffer:ib,indexBufferOffset:0)
        enc.endEncoding()
        let sync=try require(cmd.makeBlitCommandEncoder(),"sync");sync.synchronize(resource:out);sync.endEncoding()
        cmd.commit();cmd.waitUntilCompleted()
        guard cmd.status == .completed else { throw ReviewError.failed(String(describing:cmd.error)) }
        var actual=[UInt8](repeating:0,count:W*H*4)
        actual.withUnsafeMutableBytes { out.getBytes($0.baseAddress!,bytesPerRow:W*4,from:MTLRegionMake2D(0,0,W,H),mipmapLevel:0) }
        wall.append(Double(DispatchTime.now().uptimeNanoseconds-start)/1e6)
        if cmd.gpuEndTime>cmd.gpuStartTime && cmd.gpuStartTime>0 {gpu.append((cmd.gpuEndTime-cmd.gpuStartTime)*1000)}
        var diff=0
        for y in 0..<H { for x in 0..<W {
            let v=Double(y)+0.5-oy,u=Double(x)+0.5-ox-shear*v
            let valid=u>=0 && u<Double(art.width) && v>=0 && v<Double(art.height)
            let si=valid ? (Int(v)*art.width+Int(u))*4 : 0,di=(y*W+x)*4
            var mismatch=false
            for k in 0..<4 { let delta=abs(Int(actual[di+k])-Int(valid ? art.bytes[si+k]:0));if delta>0 { mismatch=true;maxDelta=max(maxDelta,delta) } }
            if mismatch {diff+=1}
        }}
        changed+=diff;if diff==0{exact+=1}
    }
    return Result(device:device.name,layer:label,frames:8,exactFrames:exact,differingPixels:changed,comparedPixels:8*W*H,maxChannelDelta:maxDelta,triangles:8*indices.count/3,textureUploads:1,vertexBuffers:1,indexBuffers:1,medianWallMS:wall.sorted()[wall.count/2],medianGPUms:gpu.isEmpty ? nil:gpu.sorted()[gpu.count/2],gpuTimingSamples:gpu.count)
}
do {
    let args=CommandLine.arguments.dropFirst()
    guard !args.isEmpty else { throw ReviewError.failed("provide_pngs") }
    let devices=MTLCopyAllDevices()
    guard !devices.isEmpty else {throw ReviewError.failed("no_metal_device")}
    var results=[Result]()
    for device in devices { for path in args {results.append(try run(device,load(path),URL(fileURLWithPath:path).lastPathComponent))} }
    let encoder=JSONEncoder();encoder.outputFormatting=[.prettyPrinted,.sortedKeys]
    print(String(decoding:try encoder.encode(results),as:UTF8.self))
} catch { fputs("RC173 FAIL \(error)\n",stderr);exit(1) }
