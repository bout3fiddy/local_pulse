#!/usr/bin/env bun

import { executeCli } from "./cli";

const execution = await executeCli(process.argv.slice(2));
process.stdout.write(execution.output);
process.exit(execution.exitCode);
