import Foundation
import Metal
import CoreGraphics
import ImageIO

struct Vertex { var position: SIMD2<Float>; var uv: SIMD2<Float> }
struct Art { let width: Int; let height: Int; let bytes: [UInt8] }
struct LayerSpec: Codable { let file: String; let index: Int; let x: Int; let y: Int; let w: Int; let h: Int }
struct Result: Codable {
    let device: String, frames: Int, exactFrames: Int, differingPixels: Int, comparedPixels: Int, maxChannelDelta: Int, pixelsAboveTwo: Int
    let layers: Int, triangles: Int, drawCalls: Int, textureUploads: Int, vertexBuffers: Int, indexBuffers: Int
    let medianWallMS: Double, medianGPUms: Double?, gpuTimingSamples: Int, overlapSamples: Int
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
// Review layer order follows rear hair, legs/feet, arms/hands, torso, head and fringe.
// Does not reproduce procedural connector patches or skeletal transforms.
let order=[16,15,10,9,12,11,14,13,4,3,6,5,8,7,2,1,0]
func run(_ device: MTLDevice,_ specs: [LayerSpec],_ arts: [Art]) throws -> Result {
    let W=700,H=1000,n=8,N=8,verticesPerLayer=81
    let queue=try require(device.makeCommandQueue(),"queue")
    let lib=try device.makeLibrary(source:shader,options:nil)
    let pd=MTLRenderPipelineDescriptor()
    pd.vertexFunction=lib.makeFunction(name:"vs");pd.fragmentFunction=lib.makeFunction(name:"fs")
    let attachment=pd.colorAttachments[0]!
    attachment.pixelFormat = .rgba8Unorm
    attachment.isBlendingEnabled=true
    attachment.rgbBlendOperation = .add;attachment.alphaBlendOperation = .add
    attachment.sourceRGBBlendFactor = .one;attachment.destinationRGBBlendFactor = .oneMinusSourceAlpha
    attachment.sourceAlphaBlendFactor = .one;attachment.destinationAlphaBlendFactor = .oneMinusSourceAlpha
    let pipeline=try device.makeRenderPipelineState(descriptor:pd)
    var textures=[MTLTexture]()
    for art in arts {
        let td=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:art.width,height:art.height,mipmapped:false)
        td.usage = .shaderRead;td.storageMode = .managed
        let tex=try require(device.makeTexture(descriptor:td),"texture")
        art.bytes.withUnsafeBytes {tex.replace(region:MTLRegionMake2D(0,0,art.width,art.height),mipmapLevel:0,withBytes:$0.baseAddress!,bytesPerRow:art.width*4)}
        textures.append(tex)
    }
    let od=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:W,height:H,mipmapped:false)
    od.usage = .renderTarget;od.storageMode = .managed
    let out=try require(device.makeTexture(descriptor:od),"target")
    var indices=[UInt16]()
    for j in 0..<n {for i in 0..<n {let a=UInt16(j*(n+1)+i),b=a+1,c=a+UInt16(n+1),d=c+1;indices += [a,b,d,a,d,c]}}
    let ib=try require(indices.withUnsafeBytes{device.makeBuffer(bytes:$0.baseAddress!,length:$0.count,options:.storageModeShared)},"index")
    let vertexStride=verticesPerLayer*MemoryLayout<Vertex>.stride
    let vb=try require(device.makeBuffer(length:vertexStride*arts.count,options:.storageModeShared),"vertex")
    let ptr=vb.contents().bindMemory(to:Vertex.self,capacity:verticesPerLayer*arts.count)
    var exact=0,changed=0,maxDelta=0,aboveTwo=0,overlap=0,wall=[Double](),gpu=[Double]()
    for f in 0..<N {
        // Translation of entire character, plus a bounded whole-layer shear on later poses.
        let dx=[0,-16,16,0,0,-12,12,0][f],dy=[0,0,-8,8,0,0,0,0][f]
        let shear=f<4 ? 0.0 : (f%2==0 ? 0.03125 : -0.03125)
        for i in order {
            let a=arts[i],s=specs[i]
            for j in 0...n {for k in 0...n {
                let u=Double(k*a.width)/Double(n),v=Double(j*a.height)/Double(n)
                // Shared shear in global coordinates retains layer alignment.
                let y=Double(s.y+dy)+v,x=Double(s.x+dx)+u+shear*(Double(s.y)+v-500)
                ptr[i*verticesPerLayer+j*(n+1)+k]=Vertex(position:SIMD2(Float(2*x/Double(W)-1),Float(1-2*y/Double(H))),uv:SIMD2(Float(u),Float(v)))
            }}
        }
        let start=DispatchTime.now().uptimeNanoseconds
        let cmd=try require(queue.makeCommandBuffer(),"command")
        let pass=MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture=out;pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store;pass.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,0)
        let enc=try require(cmd.makeRenderCommandEncoder(descriptor:pass),"encoder")
        enc.setRenderPipelineState(pipeline)
        for i in order {
            enc.setVertexBuffer(vb,offset:i*vertexStride,index:0);enc.setFragmentTexture(textures[i],index:0)
            enc.drawIndexedPrimitives(type:.triangle,indexCount:indices.count,indexType:.uint16,indexBuffer:ib,indexBufferOffset:0)
        }
        enc.endEncoding()
        let sync=try require(cmd.makeBlitCommandEncoder(),"sync");sync.synchronize(resource:out);sync.endEncoding()
        cmd.commit();cmd.waitUntilCompleted()
        guard cmd.status == .completed else {throw ReviewError.failed(String(describing:cmd.error))}
        var actual=[UInt8](repeating:0,count:W*H*4),reference=actual
        actual.withUnsafeMutableBytes{out.getBytes($0.baseAddress!,bytesPerRow:W*4,from:MTLRegionMake2D(0,0,W,H),mipmapLevel:0)}
        wall.append(Double(DispatchTime.now().uptimeNanoseconds-start)/1e6)
        if cmd.gpuEndTime>cmd.gpuStartTime && cmd.gpuStartTime>0{gpu.append((cmd.gpuEndTime-cmd.gpuStartTime)*1000)}
        // Independent integer premultiplied source-over reference, nearest texel.
        for i in order {
            let a=arts[i],s=specs[i]
            for y in max(0,s.y+dy)..<min(H,s.y+dy+a.height) {
                let v=y-s.y-dy,shift=shear*(Double(s.y+v)+0.5-500)
                let left=Double(s.x+dx)+shift
                let lo=max(0,Int(ceil(left-0.5))),hi=min(W,Int(ceil(left+Double(a.width)-0.5)))
                if lo>=hi{continue}
                for x in lo..<hi {
                    let u=Int(floor(Double(x)+0.5-left))
                    if u<0||u>=a.width{continue}
                    let si=(v*a.width+u)*4,di=(y*W+x)*4,alpha=Int(a.bytes[si+3])
                    if alpha==0{continue}
                    if reference[di+3]>0 && alpha<255{overlap+=1}
                    for k in 0..<4 {
                        let val=Int(a.bytes[si+k])+(Int(reference[di+k])*(255-alpha)+127)/255
                        reference[di+k]=UInt8(clamping:val)
                    }
                }
            }
        }
        var fd=0
        for i in stride(from:0,to:actual.count,by:4) {
            var md=0
            for k in 0..<4 {md=max(md,abs(Int(actual[i+k])-Int(reference[i+k])))}
            if md>0{fd+=1};if md>2{aboveTwo+=1};maxDelta=max(maxDelta,md)
        }
        changed+=fd;if fd==0{exact+=1}
    }
    return Result(device:device.name,frames:N,exactFrames:exact,differingPixels:changed,comparedPixels:N*W*H,maxChannelDelta:maxDelta,pixelsAboveTwo:aboveTwo,layers:arts.count,triangles:N*arts.count*indices.count/3,drawCalls:N*arts.count,textureUploads:arts.count,vertexBuffers:1,indexBuffers:1,medianWallMS:wall.sorted()[wall.count/2],medianGPUms:gpu.isEmpty ? nil:gpu.sorted()[gpu.count/2],gpuTimingSamples:gpu.count,overlapSamples:overlap)
}
do {
    guard CommandLine.arguments.count==2 else{throw ReviewError.failed("provide_manifest")}
    let url=URL(fileURLWithPath:CommandLine.arguments[1])
    let specs=try JSONDecoder().decode([LayerSpec].self,from:Data(contentsOf:url)).sorted{$0.index<$1.index}
    guard specs.map({$0.index})==Array(0..<17) else{throw ReviewError.failed("invalid_layers")}
    let arts=try specs.map{try load(url.deletingLastPathComponent().appendingPathComponent($0.file).path)}
    guard zip(specs,arts).allSatisfy({$0.w==$1.width && $0.h==$1.height}) else{throw ReviewError.failed("art_dimensions")}
    let devices=MTLCopyAllDevices();guard !devices.isEmpty else{throw ReviewError.failed("no_metal")}
    let results=try devices.map{try run($0,specs,arts)}
    let encoder=JSONEncoder();encoder.outputFormatting=[.prettyPrinted,.sortedKeys]
    print(String(decoding:try encoder.encode(results),as:UTF8.self))
} catch {fputs("RC174 FAIL \(error)\n",stderr);exit(1)}
