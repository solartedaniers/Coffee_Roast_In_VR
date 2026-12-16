import { render, fireEvent, act } from '@testing-library/react';
import RoastingSimulation from './RoastingSimulation';
import es from '../../locals/es.json';

jest.mock('../../services/progressService', () => ({
  getRankingChanges: jest.fn(() => new Promise(() => {})),
}));

const USER = { id: 1, name: 'Prueba', username: 'prueba', email: 'prueba@example.com', role: 'USER', knowledgeLevel: 'BEGINNER' };

describe('RoastingSimulation', () => {
  it('drops the bottom padding only before the oven is turned on', () => {
    const { container, getByRole } = render(
      <RoastingSimulation texts={es.simulation} profileTexts={es.profile} knowledgeTexts={es.knowledgeLevel}
        currentUser={USER} onLogout={jest.fn()} onUserUpdate={jest.fn()} />,
    );
    const layout = container.querySelector('.sim-layout');
    expect(layout).toHaveClass('sim-layout-idle');

    act(() => {
      fireEvent.click(getByRole('button', { name: es.simulation.buttons.startPreheat }));
    });

    expect(layout).not.toHaveClass('sim-layout-idle');
  });
});
