#!/usr/bin/env node
import * as cdk from "aws-cdk-lib";
import { InferenceHarnessStack } from "../lib/inference-harness-stack";

const app = new cdk.App();

// Account/region are read from the environment (CDK_DEFAULT_*) populated by the
// AWS CLI/SDK credential chain — never hardcoded (see CLAUDE.md). Override per
// deploy with `cdk deploy -c account=... -c region=...` if needed.
const account =
  app.node.tryGetContext("account") ?? process.env.CDK_DEFAULT_ACCOUNT;
const region =
  app.node.tryGetContext("region") ?? process.env.CDK_DEFAULT_REGION;

new InferenceHarnessStack(app, "InferenceHarnessStack", {
  env: { account, region },
  description:
    "Distributed batch-inference / eval harness — scaling experiment (BUILD_SPEC Phase 0 base stack).",
});

app.synth();
