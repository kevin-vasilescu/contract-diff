# Security policy

Report vulnerabilities privately through GitHub's security advisory form on the repository.

contract-diff never fetches anything from the network and parses specs with `yaml.safe_load`, a 5 MB size cap and a node cap. Treat specs from unknown sources with care. Findings are review prompts from a documented rule table, not proof of client breakage.
