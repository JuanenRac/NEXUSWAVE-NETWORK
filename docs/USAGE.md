# Usage

`python -m nexuswave_network https://server.example` says whether an address is accepted.

`python -m nexuswave_network.discovery node-a node-b` announces the nodes to a listener on the loopback of the same computer and prints the state of each link.

## Encrypted transport

It is off unless the configuration says `enabled: true` (see [CONFIGURATION.md](CONFIGURATION.md)). With the server and the node each using its own file:

```bash
python -m nexuswave_network.transport serve --config server.json
python -m nexuswave_network.transport send --config node.json
```

## Certificates

No certificate or key is part of the repository. Create them on the computer of the installation and keep the key of the authority apart. With `openssl`, the authority:

```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj /CN=my-installation -keyout ca.key -out ca.pem
```

And one certificate per computer, here `node-a` (the server is made the same way with its own name):

```bash
openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj /CN=node-a -addext subjectAltName=DNS:node-a -addext extendedKeyUsage=serverAuth,clientAuth -keyout node-a.key -out node-a.csr
openssl x509 -req -in node-a.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 365 -copy_extensions copy -out node-a.pem
```

`-copy_extensions` needs OpenSSL 3.0 or later. A certificate stops working on its expiry date: renew it before.
