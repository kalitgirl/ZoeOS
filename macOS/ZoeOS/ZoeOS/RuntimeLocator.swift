import Foundation

enum RuntimeLocator {
    static func locateRepository() throws -> URL {
        let fm = FileManager.default
        let env = ProcessInfo.processInfo.environment
        var candidates: [URL] = []

        if let explicit = env["ZOEOS_REPO_PATH"], !explicit.isEmpty {
            candidates.append(URL(fileURLWithPath: explicit, isDirectory: true))
        }

        var cursor = URL(fileURLWithPath: fm.currentDirectoryPath, isDirectory: true)
        for _ in 0..<6 {
            candidates.append(cursor)
            cursor.deleteLastPathComponent()
        }

        let home = fm.homeDirectoryForCurrentUser
        candidates.append(home.appendingPathComponent("ZoeOS", isDirectory: true))
        candidates.append(home.appendingPathComponent("Developer/ZoeOS", isDirectory: true))
        candidates.append(home.appendingPathComponent("Documents/ZoeOS", isDirectory: true))

        for candidate in candidates {
            let launcher = candidate.appendingPathComponent("run_zoeos.py")
            if fm.fileExists(atPath: launcher.path) {
                return candidate.standardizedFileURL
            }
        }
        throw RuntimeLocationError.notFound
    }
}

enum RuntimeLocationError: LocalizedError {
    case notFound

    var errorDescription: String? {
        "Could not find run_zoeos.py. Open the Xcode project from inside the ZoeOS repository, or set ZOEOS_REPO_PATH in the scheme environment variables."
    }
}
