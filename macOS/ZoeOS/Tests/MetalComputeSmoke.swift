import Foundation
import Metal
import MetalPerformanceShaders

// Synthetic bounded diagnostic, not a model or animation-generation benchmark.
@main struct MetalComputeSmoke {
    static func main() throws {
        let devices = MTLCopyAllDevices().filter { !$0.isLowPower && !$0.hasUnifiedMemory }
        guard !devices.isEmpty else { throw NSError(domain: "MetalComputeSmoke", code: 1) }
        for device in devices {
            guard MPSSupportsMTLDevice(device), let queue = device.makeCommandQueue() else { continue }
            for n in [256, 512, 1024] {
                let count = n * n
                let length = count * MemoryLayout<Float>.stride
                let descriptor = MPSMatrixDescriptor(rows: n, columns: n, rowBytes: n * 4, dataType: .float32)
                guard let a = device.makeBuffer(length: length, options: .storageModeManaged),
                      let b = device.makeBuffer(length: length, options: .storageModeManaged),
                      let c = device.makeBuffer(length: length, options: .storageModeManaged) else {
                    throw NSError(domain: "MetalComputeSmoke", code: 2)
                }
                let ap = a.contents().bindMemory(to: Float.self, capacity: count)
                let bp = b.contents().bindMemory(to: Float.self, capacity: count)
                for i in 0..<count {
                    ap[i] = Float((i * 17 + i / n * 3) % 31 - 15) / 16
                    bp[i] = Float((i * 13 + i / n * 7) % 29 - 14) / 16
                }
                a.didModifyRange(0..<length)
                b.didModifyRange(0..<length)
                let am = MPSMatrix(buffer: a, descriptor: descriptor)
                let bm = MPSMatrix(buffer: b, descriptor: descriptor)
                let cm = MPSMatrix(buffer: c, descriptor: descriptor)
                let kernel = MPSMatrixMultiplication(device: device, transposeLeft: false, transposeRight: false,
                    resultRows: n, resultColumns: n, interiorColumns: n, alpha: 1, beta: 0)
                var samples: [Double] = []
                for i in 0..<18 {
                    guard let command = queue.makeCommandBuffer() else { throw NSError(domain: "MetalComputeSmoke", code: 3) }
                    let start = DispatchTime.now().uptimeNanoseconds
                    kernel.encode(commandBuffer: command, leftMatrix: am, rightMatrix: bm, resultMatrix: cm)
                    guard let blit = command.makeBlitCommandEncoder() else { throw NSError(domain: "MetalComputeSmoke", code: 4) }
                    blit.synchronize(resource: c)
                    blit.endEncoding()
                    command.commit()
                    command.waitUntilCompleted()
                    guard command.status == .completed else { throw command.error ?? NSError(domain: "MetalComputeSmoke", code: 5) }
                    let ms = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e6
                    if i >= 3 { samples.append(ms) }
                }
                let cp = c.contents().bindMemory(to: Float.self, capacity: count)
                var maxError = 0.0
                // Exact full output reference, with periodic deterministic inputs.
                for row in 0..<n {
                    for col in 0..<n {
                        var expected = 0.0
                        for k in 0..<n { expected += Double(ap[row*n+k]) * Double(bp[k*n+col]) }
                        let error = abs(Double(cp[row*n+col]) - expected)
                        guard error.isFinite, error < 0.001 else { throw NSError(domain: "MetalComputeSmoke", code: 6) }
                        maxError = max(maxError, error)
                    }
                }
                let row: [String: Any] = ["scope": "synthetic_metal_fp32_matmul", "device": device.name,
                    "dimension": n, "median_wall_ms": samples.sorted()[samples.count/2],
                    "max_wall_ms": samples.max()!, "verified_elements": count,
                    "max_absolute_error": maxError, "iterations": samples.count,
                    "buffer_bytes": length * 3, "generation_ready": false]
                print(String(data: try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]), encoding: .utf8)!)
            }
        }
    }
}
