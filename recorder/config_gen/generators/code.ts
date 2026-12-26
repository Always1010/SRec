// LiveStudy 2026-12-26: generate without the upstream solution or its format tool.
import { ConfigEntry, ConfigEntryType } from "../types"
import builderCore from "./codeCore"
import builderCli from "./codeCli"
import builderSchema from "./codeSchema"
import builderWeb from "./codeWeb"
import { data } from "../data"
import { resolve } from "path"
import { writeFileSync } from "fs"

interface SectionInfoMap {
    [key: string]: SectionInfo
}

interface SectionInfo {
    readonly path: string
    readonly header: boolean,
    readonly build: ((data: ConfigEntry[]) => string)
}

const map: SectionInfoMap = {
    core: {
        path: './BililiveRecorder.Core/Config/V3/Config.gen.cs',
        header: true,
        build: builderCore
    },
    cli: {
        path: './BililiveRecorder.Cli/Configure/ConfigInstructions.gen.cs',
        header: true,
        build: builderCli
    },
    web: {
        path: './BililiveRecorder.Web/Models/Config.gen.cs',
        header: true,
        build: builderWeb
    },
    schema: {
        path: './configV3.schema.json',
        header: false,
        build: builderSchema
    }
}

const HEADER = `// ******************************
//  GENERATED CODE, DO NOT EDIT MANUALLY.
//  SEE /config_gen/README.md
// ******************************\n\n`

export default function code(sections: string[]): void {
    for (let i = 0; i < sections.length; i++) {
        const info = map[sections[i]]
        if (!info) continue;

        let text = info.build(data)

        if (info.header)
            text = HEADER + text

        const fullPath = resolve(__dirname, "../..", info.path)

        writeFileSync(fullPath, text, { encoding: 'utf8' })
    }
}
