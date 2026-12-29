"""Node selection policies shared by the QX and Shadowrocket generators."""

SERVICES = ('AI', 'Overseas')
DIRECT_FIRST = set()


def qx_policies():
    return [f'static={service}, server-tag-regex=.+' for service in SERVICES]


def shadowrocket_groups():
    lines = ['[Proxy Group]', 'Manual = select,policy-regex-filter=.+']
    for service in SERVICES:
        lines.append(f'{service}Nodes = select,policy-regex-filter=.+')
    for service in ('Gateway', *SERVICES):
        choices = ['PROXY'] if service == 'Gateway' else ['Gateway', service + 'Nodes']
        choices.append('Manual')
        if service in DIRECT_FIRST:
            choices.insert(0, 'DIRECT')
        elif service != 'Gateway':
            choices.append('DIRECT')
        lines.append(f'{service} = select,' + ','.join(choices) + ',policy-select-name=' + choices[0])
    return lines
