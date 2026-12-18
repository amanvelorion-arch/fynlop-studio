import "server-only";
import { EC2Client } from "@aws-sdk/client-ec2";

function staticAwsCredentials() {
  const accessKeyId =
    process.env.AWS_ACCESS_KEY_ID?.trim() ||
    process.env.AWS_ACESESS_KEY?.trim() ||
    process.env.Access_Key?.trim();
  const secretAccessKey =
    process.env.AWS_SECRET_ACCESS_KEY?.trim() ||
    process.env.AWS_SECRET_KEY?.trim() ||
    process.env.Secret_Access_Key?.trim();

  if (Boolean(accessKeyId) !== Boolean(secretAccessKey)) {
    throw new Error(
      "AWS credentials are incomplete. Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY together.",
    );
  }

  return accessKeyId && secretAccessKey
    ? { accessKeyId, secretAccessKey }
    : undefined;
}

export function createEc2Client() {
  return new EC2Client({
    region: "us-east-1",
    credentials: staticAwsCredentials(),
  });
}
