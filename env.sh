# Source this after logging in to the object store, e.g. on SURF:
#   srams3 -t <your-target>      # sets AWS_ACCESS_KEY_ID/SECRET/SESSION_TOKEN/ENDPOINT_URL/REGION
#   source env.sh
# Any S3 store works (LUMI-O, MinIO, ...): set the AWS_* variables yourself instead, or name an
# rclone remote that already holds the keys (e.g. one made by LUMI's lumio-conf):
#   export S3_RCLONE_REMOTE=lumi-<project>-private
# The keys are then read from that remote into this process's environment only, never printed.

if [[ -n "${S3_RCLONE_REMOTE:-}" ]]; then
    _conf=$(rclone config show "$S3_RCLONE_REMOTE" 2>/dev/null) || {
        echo "env.sh: no rclone remote '$S3_RCLONE_REMOTE' (rclone listremotes)" >&2; return 1 2>/dev/null || exit 1; }
    _get() { awk -F' = ' -v k="$1" '$1 == k { print $2; exit }' <<<"$_conf"; }
    export AWS_ACCESS_KEY_ID=$(_get access_key_id) AWS_SECRET_ACCESS_KEY=$(_get secret_access_key)
    export AWS_ENDPOINT_URL=$(_get endpoint) AWS_REGION=$(_get region)
    [[ -n $AWS_REGION ]] || export AWS_REGION=us-east-1
    [[ $AWS_ENDPOINT_URL == http* ]] || export AWS_ENDPOINT_URL=https://$AWS_ENDPOINT_URL
    unset AWS_SESSION_TOKEN AWS_SESSION_EXPIRATION _conf  # a SURF session token would break the signature
    unset -f _get
fi

if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_ENDPOINT_URL:-}" ]]; then
    echo "env.sh: AWS_ACCESS_KEY_ID / AWS_ENDPOINT_URL not set. On SURF run: srams3 -t <target>" >&2
    return 1 2>/dev/null || exit 1
fi

# Ceph RGW (SURF, LUMI-O) rejects the default checksums of boto3>=1.36 / aws-cli>=2.23.
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_required

# rclone remote "objstore:" defined from the environment only: no config file, no secrets on disk.
export RCLONE_CONFIG_OBJSTORE_TYPE=s3
export RCLONE_CONFIG_OBJSTORE_PROVIDER=Ceph
export RCLONE_CONFIG_OBJSTORE_ENV_AUTH=true
export RCLONE_CONFIG_OBJSTORE_ENDPOINT="$AWS_ENDPOINT_URL"
export RCLONE_CONFIG_OBJSTORE_REGION="${AWS_REGION:-default}"

# Short-lived credentials (SURF: at most 12h). Jobs inherit them from the submitting shell,
# so the job must finish before they expire.
if [[ -n "${AWS_SESSION_EXPIRATION:-}" ]]; then
    left=$(( $(date -d "$AWS_SESSION_EXPIRATION" +%s) - $(date +%s) ))
    echo "env.sh: credentials valid for $(( left / 60 )) more minutes (until $AWS_SESSION_EXPIRATION)" >&2
    (( left < 3600 )) && echo "env.sh: WARNING less than 1h left, run srams3 again" >&2
fi
true
