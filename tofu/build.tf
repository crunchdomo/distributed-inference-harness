# Step 4 — build & push the worker image (null_resource + local-exec).
# Fill in per TUTORIAL.md "Step 4". Use filemd5() of the worker files as triggers so
# it only rebuilds on change, and depends_on the ECR repo.
# TODO: resource "null_resource" "build_push" { triggers {...}, provisioner "local-exec" {...} }
