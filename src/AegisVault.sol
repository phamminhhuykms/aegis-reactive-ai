// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import "@reactive/src/base/AbstractCallback.sol";
import "@reactive/src/interfaces/IPayable.sol";

/// @title Aegis Vault – holds funds and reacts to protection requests from AegisReactive
/// @notice Receives callbacks from the Reactive system and manages protected mode.
contract AegisVault is AbstractCallback {
    address public owner;
    bool public protectedMode;
    uint256 public lastInferenceId;
    uint256 public lastConfidence;
    uint256 public protectionCount;
    uint256 public totalDeposits;

    mapping(address => uint256) public balanceOf;

    event Deposited(address indexed user, uint256 amount);
    event ProtectionActivated(
        address indexed reactive,
        uint256 inferenceId,
        uint256 confidence
    );
    event ProtectionCleared(address indexed by);

    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner");
        _;
    }

    /// @dev Deploys the vault with a callback proxy and the reactive contract address.
    /// @param callbackProxy_ Proxy contract that delivers (and bills) callbacks on this chain.
    /// @param reactive_ Address of the reactive contract that will invoke `protect`.
    constructor(IPayable callbackProxy_, address reactive_)
        payable
        AbstractCallback(callbackProxy_, reactive_)
    {
        owner = msg.sender;
    }

    /// @notice Deposit ETH into the vault (cannot deposit while protected).
    function deposit() external payable {
        require(msg.value > 0, "Zero deposit");
        require(!protectedMode, "Vault is protected");
        balanceOf[msg.sender] += msg.value;
        totalDeposits += msg.value;
        emit Deposited(msg.sender, msg.value);
    }

    /// @notice Called by the Reactive Network (via the callback proxy) to activate protection.
    /// @param reactive_ The reactive contract address, injected by the network (must match the authorized sender).
    /// @param inferenceId_ ID of the inference that triggered protection.
    /// @param confidence_ Confidence level of the inference.
    function protect(
        address reactive_,
        uint256 inferenceId_,
        uint256 confidence_
    )
        external
        onlyServiceProvider
        onlyCallbackSender(reactive_)
    {
        protectedMode = true;
        lastInferenceId = inferenceId_;
        lastConfidence = confidence_;
        protectionCount += 1;
        emit ProtectionActivated(reactive_, inferenceId_, confidence_);
    }

    /// @notice Clears the protected state; only the vault owner may call.
    function clearProtection() external onlyOwner {
        protectedMode = false;
        emit ProtectionCleared(msg.sender);
    }

    /// @notice Allows anyone to settle outstanding debt from the contract's own balance.
    function coverDebt() external {
        _coverDebt();
    }
}
