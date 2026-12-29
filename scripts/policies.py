"""Node selection policies shared by the QX and Shadowrocket generators."""

SERVICES = ('AI', 'Overseas')
DIRECT_FIRST = set()


def qx_policies(airport=False):
    scope = 'resource-tag-regex=^Airport$' if airport else 'server-tag-regex=.+'
    manual = 'Manual' if airport else 'Nodes'
    lines = [f'static={manual}, {scope}', f'available=Failover, {scope}',
             f'url-latency-benchmark=Fastest, {scope}, check-interval=600, alive-checking=false, tolerance=50']
    for service in SERVICES:
        lines.append(f'static={service}Nodes, {scope}')
    for service in (*SERVICES, *(['Default'] if airport else [])):
        choices = ['Failover', 'proxy'] if airport else ['proxy', 'Failover']
        if service in SERVICES:
            choices.insert(1, service + 'Nodes')
        choices += [manual, 'Fastest']
        if service in DIRECT_FIRST:
            choices.insert(0, 'direct')
        elif not airport:
            choices.append('direct')
        lines.append(f'static={service}, ' + ', '.join(choices))
    return lines


def shadowrocket_groups():
    check = 'url=https://www.gstatic.com/generate_204,interval=600,timeout=5'
    lines = ['[Proxy Group]', 'Manual = select,policy-regex-filter=.+',
             f'Fastest = url-test,{check},tolerance=50,policy-regex-filter=.+',
             f'Failover = fallback,{check},policy-regex-filter=.+']
    for service in SERVICES:
        lines.append(f'{service}Nodes = select,policy-regex-filter=.+')
    for service in ('Gateway', *SERVICES):
        choices = ['PROXY'] if service == 'Gateway' else ['Gateway', service + 'Nodes']
        choices += ['Manual', 'Fastest', 'Failover']
        if service in DIRECT_FIRST:
            choices.insert(0, 'DIRECT')
        elif service != 'Gateway':
            choices.append('DIRECT')
        lines.append(f'{service} = select,' + ','.join(choices) + ',policy-select-name=' + choices[0])
    return lines
